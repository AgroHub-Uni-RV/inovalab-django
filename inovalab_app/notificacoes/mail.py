import smtplib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.mail.backends.smtp import EmailBackend
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from inovalab_app.notificacoes.catalog import EVENT_LABELS
from inovalab_app.notificacoes.models import RemetenteNotificacao


MAILER = 'inovalab_notifications'


class SenderUnavailable(Exception):
    pass


@sensitive_variables()
def cipher():
    try:
        return Fernet(getattr(settings, 'INOVALAB_NOTIFICATIONS_KEY', ''))
    except (TypeError, ValueError):
        raise SenderUnavailable('Configure a chave de criptografia do ambiente.') from None


def get_sender():
    sender = RemetenteNotificacao.objects.first()
    if not sender:
        raise SenderUnavailable('Cadastre a conta remetente.')
    return sender


@sensitive_variables()
def sender_password(sender):
    try:
        return cipher().decrypt(sender.segredo_cifrado).decode()
    except InvalidToken:
        raise SenderUnavailable('Salve uma nova senha de app para o remetente.') from None


class NotificationSMTPBackend(EmailBackend):
    @sensitive_variables()
    def __init__(self, **kwargs):
        sender = get_sender()
        super().__init__(
            host=getattr(settings, 'INOVALAB_NOTIFICATIONS_SMTP_HOST', 'smtp.gmail.com'),
            port=getattr(settings, 'INOVALAB_NOTIFICATIONS_SMTP_PORT', 587),
            username=sender.email, password=sender_password(sender), use_tls=True, timeout=10, **kwargs,
        )

    def send_messages(self, email_messages):
        for message in email_messages:
            message.from_email = f'InovaLab <{self.username}>'
        return super().send_messages(email_messages)


def send_notification(recipient, sender, *, event=None, message_id=None):
    title = EVENT_LABELS.get(event.tipo, event.tipo) if event else 'Teste de envio'
    details = {**event.dados} if event else {}
    if event:
        if event.ator:
            details['Ação realizada por'] = event.ator
        details['Registrado em'] = timezone.localtime(event.instante).strftime('%d/%m/%Y às %H:%M')
    context = {
        'title': title, 'details': details,
        'intro': 'Uma atividade foi registrada no InovaLab.' if event else
                 'A conta remetente do InovaLab está pronta para enviar notificações.',
    }
    body = '\n'.join(['InovaLab', title, context['intro'], '',
                      *(f'{label}: {value}' for label, value in details.items())])
    headers = {'Message-ID': f'<{message_id}@inovalab.notifications>'} if message_id else None
    email = EmailMultiAlternatives(f'InovaLab | {title}', body, f'InovaLab <{sender.email}>', [recipient], headers=headers)
    email.attach_alternative(render_to_string('inovalab_app/notificacoes/email.html', context), 'text/html')
    if not email.send(using=MAILER):
        raise smtplib.SMTPException('O servidor não aceitou o envio.')
