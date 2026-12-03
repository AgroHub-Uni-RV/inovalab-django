from datetime import date, time, timedelta
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.mail.backends.smtp import EmailBackend
from django.db import transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from vercel.queue import RetryAfter

from inovalab_app.agenda.services import review_booking, save_booking
from inovalab_app.materiais.models import Material
from inovalab_app.notificacoes.delivery import process_deliveries
from inovalab_app.notificacoes.events import record_event
from inovalab_app.notificacoes.models import (AssinaturaNotificacao, DestinatarioNotificacao, EntregaNotificacao,
                                            EventoNotificacao, RemetenteNotificacao)
from inovalab_app.notificacoes.vercel_worker import process_notifications
from inovalab_app.tarefas.services import delete_task, set_task_status
from inovalab_app.tests.agenda.helpers import service_data


KEY = Fernet.generate_key().decode()
MAILERS = {'inovalab_notifications': {'BACKEND': 'django.core.mail.backends.locmem.EmailBackend'}}


@override_settings(INOVALAB_NOTIFICATIONS_KEY=KEY, INOVALAB_NOTIFICATIONS_SMTP_HOST='smtp.gmail.com',
                   INOVALAB_NOTIFICATIONS_SMTP_PORT=587, MAILERS=MAILERS)
class NotificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.admin = users.create_superuser('gestor-notificacoes', email='admin@example.test')
        cls.staff = users.create_user('tecnico-notificacoes', is_staff=True)
        cls.external = users.create_user('solicitante-notificacoes', first_name='Joana')

    def setUp(self):
        self.client.force_login(self.admin)

    def subscribe(self, email, *kinds):
        recipient = DestinatarioNotificacao.objects.create(email=email)
        AssinaturaNotificacao.objects.bulk_create(
            AssinaturaNotificacao(destinatario=recipient, tipo=kind) for kind in kinds
        )
        return recipient

    def configure_sender(self, password='segredo de teste'):
        return self.client.post(reverse('notificacoes:sender'), {'email': 'remetente@example.test', 'senha': password})

    def test_routes_are_restricted_and_sidebar_position(self):
        root = reverse('notificacoes:recipients')
        response = self.client.get(root)
        links = [item['label'] for item in response.context['nav_items']]
        self.assertEqual(links[-3:], ['Infraestrutura', 'Notificações', 'Perfil'])
        self.assertIn('no-store', response.headers['Cache-Control'])

        recipient = self.subscribe('destino@example.test', 'agenda.criar')
        for actor in (self.staff, self.external):
            self.client.force_login(actor)
            for route, args in (('recipients', []), ('recipient', [recipient.pk]), ('history', []), ('sender', [])):
                self.assertEqual(self.client.get(reverse('notificacoes:' + route, args=args)).status_code, 403)
            self.assertEqual(self.client.post(reverse('notificacoes:delete', args=[recipient.pk])).status_code, 403)
            self.assertEqual(self.configure_sender().status_code, 403)
        self.client.logout()
        self.assertRedirects(self.client.get(root), reverse('accounts:login') + '?next=' + root,
                             fetch_redirect_response=False)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        self.assertEqual(csrf_client.post(root, {}).status_code, 403)
        self.assertTrue(DestinatarioNotificacao.objects.filter(pk=recipient.pk).exists())

    def test_crud_and_independent_event_choices(self):
        create = reverse('notificacoes:recipients')
        first = {'email': 'PRIMEIRO@EXAMPLE.TEST', 'ativo': 'on', 'eventos': ['agenda.criar', 'tarefa.atribuir']}
        second = {'email': 'segundo@example.test', 'ativo': 'on', 'eventos': ['tarefa.concluir']}
        self.assertEqual(self.client.post(create, first).status_code, 302)
        self.assertEqual(self.client.post(create, second).status_code, 302)
        self.assertContains(self.client.post(create, first), 'já está cadastrado')
        recipient = DestinatarioNotificacao.objects.get(email=first['email'].lower())
        edit = reverse('notificacoes:recipient', args=[recipient.pk])
        self.assertEqual(set(self.client.get(edit).context['selected_events']), set(first['eventos']))
        invalid = self.client.post(edit, dict(first, eventos=['agenda.inexistente']))
        self.assertTrue(invalid.context['form'].has_error('eventos', 'invalid_choice'))
        self.client.post(edit, dict(first, eventos=['agenda.criar']))
        self.assertEqual(set(recipient.assinaturas.values_list('tipo', flat=True)), {'agenda.criar'})
        booking_event = record_event('agenda.criar')
        other_event = record_event('tarefa.concluir')
        self.assertEqual(booking_event.entregas.get().email, recipient.email)
        self.assertEqual(other_event.entregas.get().email, second['email'])
        delete = reverse('notificacoes:delete', args=[recipient.pk])
        self.assertEqual(self.client.get(delete).status_code, 405)
        self.assertEqual(self.client.post(delete).status_code, 302)
        self.assertFalse(DestinatarioNotificacao.objects.filter(pk=recipient.pk).exists())
        self.assertIsNone(booking_event.entregas.get().destinatario_id)

    def test_sender_secret_is_encrypted_write_only_and_rotatable(self):
        self.assertEqual(self.configure_sender().status_code, 302)
        sender = RemetenteNotificacao.objects.get()
        original = sender.segredo_cifrado
        self.assertEqual(Fernet(KEY).decrypt(original), b'segredodeteste')
        url = reverse('notificacoes:sender')
        page = self.client.get(url)
        self.assertNotContains(page, original)
        self.assertNotContains(page, 'segredo de teste')
        self.assertContains(page, 'Uma senha está salva')
        self.assertEqual(self.configure_sender('').status_code, 302)
        sender.refresh_from_db()
        self.assertEqual(sender.segredo_cifrado, original)
        self.assertContains(self.client.post(url, {'email': 'nova@example.test'}), 'Informe a senha de app')
        self.assertEqual(self.configure_sender('nova senha').status_code, 302)
        sender.refresh_from_db()
        self.assertEqual(Fernet(KEY).decrypt(sender.segredo_cifrado), b'novasenha')
        recipient = self.subscribe('destino@example.test')
        response = self.client.post(reverse('notificacoes:test'), {'destinatario': recipient.pk}, follow=True)
        self.assertContains(response, 'E-mail de teste entregue ao servidor de envio.')
        self.assertEqual(mail.outbox[-1].to, [recipient.email])
        self.assertEqual(mail.outbox[-1].from_email, 'InovaLab <remetente@example.test>')

    @override_settings(MAILERS={
        'inovalab_notifications': {'BACKEND': 'inovalab_app.notificacoes.mail.NotificationSMTPBackend'},
    })
    def test_smtp_uses_saved_account_and_tls(self):
        recipient = self.subscribe('destino@example.test')
        self.configure_sender('senha de app')
        with patch.object(EmailBackend, 'send_messages', autospec=True, return_value=1) as send:
            self.client.post(reverse('notificacoes:test'), {'destinatario': recipient.pk})
        backend, messages = send.call_args.args
        self.assertEqual((backend.host, backend.port), ('smtp.gmail.com', 587))
        self.assertEqual((backend.username, backend.password), ('remetente@example.test', 'senhadeapp'))
        self.assertTrue(backend.use_tls)
        self.assertEqual(messages[0].to, [recipient.email])

    def test_booking_details_are_escaped_and_only_selected_recipients_receive_email(self):
        first = self.subscribe('visitas@example.test', 'agenda.criar')
        self.subscribe('tarefas@example.test', 'tarefa.concluir')
        self.configure_sender()
        save_booking(actor=self.external, data={'categoria': 'visita', 'data': date(2099, 11, 1),
            'hora_inicio': time(14, 30), 'hora_termino': time(15), 'quantidade_pessoas': 8,
            'observacoes': '<script>alert(1)</script>'})
        self.assertEqual(process_deliveries(10)[EntregaNotificacao.Estado.ENVIADA], 1)
        self.assertEqual(process_deliveries(10)[EntregaNotificacao.Estado.ENVIADA], 0)
        message, = mail.outbox
        self.assertEqual(message.to, [first.email])
        self.assertIn('Novo agendamento', message.subject)
        self.assertIn('Solicitante: Joana', message.body)
        self.assertIn('01/11/2099 às 14:30', message.body)
        html = message.alternatives[0].content
        self.assertIn('Quantidade de pessoas', html)
        self.assertIn('&lt;script&gt;', html)
        self.assertNotIn('<script>', html)
        response = self.client.get(reverse('notificacoes:history'), {'evento': 'agenda.criar'})
        self.assertContains(response, 'Enviada (1)')
        self.assertContains(response, first.email)
        self.assertEqual([event.tipo for event in response.context['page_obj']], ['agenda.criar'])

    def test_task_assignment_service_execution_and_rollback(self):
        booking = save_booking(actor=self.external, data=service_data())
        booking = review_booking(actor=self.admin, category='servico', booking_id=booking.pk,
                                 expected_version=booking.versao, decision='aprovar',
                                 task_data={'descricao': 'Criar protótipo', 'responsavel': self.staff})
        task = booking.created_task
        task = set_task_status(actor=self.admin, task_id=task.pk, status='criacao', expected_version=task.versao)
        task = set_task_status(actor=self.admin, task_id=task.pk, status='concluido', expected_version=task.versao)
        delete_task(actor=self.admin, task_id=task.pk, expected_version=task.versao)
        self.assertEqual(set(EventoNotificacao.objects.values_list('tipo', flat=True)), {
            'agenda.criar', 'agenda.confirmar', 'agenda.execucao_iniciar', 'agenda.execucao_concluir',
            'agenda.execucao_reabrir', 'tarefa.criar', 'tarefa.atribuir',
            'tarefa.iniciar', 'tarefa.concluir', 'tarefa.excluir',
        })
        self.subscribe('estoque@example.test', 'material.criar')
        with self.assertRaises(RuntimeError), transaction.atomic():
            record_event('material.criar')
            raise RuntimeError
        self.assertFalse(EventoNotificacao.objects.filter(tipo='material.criar').exists())
        self.assertFalse(EntregaNotificacao.objects.exists())

    def test_failed_delivery_retries_and_new_address_does_not_receive_pending_mail(self):
        original = self.subscribe('primeiro@example.test', 'agenda.criar')
        self.configure_sender()
        event = record_event('agenda.criar')
        with patch('inovalab_app.notificacoes.delivery.send_notification', side_effect=OSError):
            for _ in range(4):
                process_deliveries(10)
                event.entregas.update(disponivel_em=timezone.now() - timedelta(seconds=1))
        self.assertEqual(event.entregas.get().estado, EntregaNotificacao.Estado.FALHOU)
        self.assertContains(self.client.get(reverse('notificacoes:history')), 'Falhou (1)')
        retry_url = reverse('notificacoes:retry', args=[event.pk])
        self.assertEqual(self.client.post(retry_url).status_code, 302)
        DestinatarioNotificacao.objects.filter(pk=original.pk).update(email='outro@example.test')
        self.assertEqual(process_deliveries(10)[EntregaNotificacao.Estado.IGNORADA], 1)
        self.assertEqual(len(mail.outbox), 0)

    def test_removing_subscription_invalidates_pending_delivery(self):
        recipient = self.subscribe('destino@example.test', 'agenda.criar')
        queued = record_event('agenda.criar').entregas.get()
        self.client.post(reverse('notificacoes:recipient', args=[recipient.pk]), {'email': recipient.email, 'ativo': 'on'})
        self.client.post(reverse('notificacoes:recipient', args=[recipient.pk]),
                         {'email': recipient.email, 'ativo': 'on', 'eventos': ['agenda.criar']})
        queued.refresh_from_db()
        self.assertEqual(queued.estado, EntregaNotificacao.Estado.IGNORADA)
        self.assertEqual(record_event('agenda.criar').entregas.get().estado, EntregaNotificacao.Estado.PENDENTE)

    def test_native_admin_material_deletion_is_recorded(self):
        material = Material.objects.create(nome='Polímero', categoria='Insumo', quantidade=2, unidade='kg', fonte='Laboratório')
        response = self.client.post(reverse('admin:inovalab_app_material_delete', args=[material.pk]), {'post': 'yes'})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Material.objects.filter(pk=material.pk).exists())
        event = EventoNotificacao.objects.get(tipo='material.excluir')
        self.assertEqual(event.dados['Nome'], 'Polímero')

    @override_settings(INOVALAB_NOTIFICATIONS_VERCEL=True)
    def test_vercel_publishes_only_after_commit_with_subscribers(self):
        self.subscribe('destino@example.test', 'agenda.criar')
        with patch('inovalab_app.notificacoes.dispatch._publish') as publish:
            with self.captureOnCommitCallbacks(execute=True):
                event = record_event('agenda.criar')
                record_event('agenda.cancelar')
                with self.assertRaises(RuntimeError), transaction.atomic():
                    record_event('agenda.criar')
                    raise RuntimeError
                publish.assert_not_called()
            publish.assert_called_once_with(event.pk)

    @override_settings(INOVALAB_NOTIFICATIONS_VERCEL=True)
    def test_vercel_worker_retries_then_drains_remaining_deliveries(self):
        self.subscribe('destino@example.test', 'agenda.criar')
        self.configure_sender()
        first = record_event('agenda.criar')
        second = record_event('agenda.criar')
        with patch('django.db.close_old_connections'):
            with patch('inovalab_app.notificacoes.delivery.send_notification', side_effect=OSError):
                with self.assertRaises(RetryAfter):
                    process_notifications({'evento': first.pk})
            self.assertEqual(second.entregas.get().tentativas, 0)
            first.entregas.update(disponivel_em=timezone.now())
            process_notifications({'schedule': 'recuperar-notificacoes'})
        self.assertEqual(EntregaNotificacao.objects.filter(estado=EntregaNotificacao.Estado.ENVIADA).count(), 2)
        self.assertEqual(len(mail.outbox), 2)
