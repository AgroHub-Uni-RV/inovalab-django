from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from inovalab_app.adapters.host import get_adapter, is_business_admin
from inovalab_app.notificacoes.catalog import EVENT_GROUPS, EVENT_LABELS
from inovalab_app.notificacoes.dispatch import dispatch_after_commit
from inovalab_app.notificacoes.events import record_event
from inovalab_app.notificacoes.forms import RecipientForm, SenderForm, TestEmailForm
from inovalab_app.notificacoes.mail import SenderUnavailable, cipher, get_sender, send_notification, sender_password
from inovalab_app.notificacoes.models import (AssinaturaNotificacao, DestinatarioNotificacao, EntregaNotificacao,
                                            EventoNotificacao, RemetenteNotificacao)


def admin_only(view):
    @never_cache
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), get_adapter().identity_context(request)['login_url'])
        if not is_business_admin(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapped


@admin_only
@require_http_methods(['GET', 'HEAD', 'POST'])
def recipients(request, pk=None):
    recipient = get_object_or_404(DestinatarioNotificacao, pk=pk) if pk else None
    initial_events = recipient.assinaturas.values_list('tipo', flat=True) if recipient else []
    form = RecipientForm(request.POST if request.method == 'POST' else None, instance=recipient,
                         initial={'eventos': list(initial_events)})
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                saved = form.save(commit=False)
                if recipient is None:
                    saved.save()
                elif not DestinatarioNotificacao.objects.filter(pk=pk).update(email=saved.email, ativo=saved.ativo):
                    raise Http404
                kinds = set(form.cleaned_data['eventos'])
                saved.assinaturas.exclude(tipo__in=kinds).delete()
                existing = set(saved.assinaturas.values_list('tipo', flat=True))
                AssinaturaNotificacao.objects.bulk_create([
                    AssinaturaNotificacao(destinatario=saved, tipo=kind) for kind in kinds - existing
                ])
                if recipient:
                    pending = EntregaNotificacao.objects.filter(destinatario=saved, estado=EntregaNotificacao.Estado.PENDENTE)
                    if saved.ativo and 'email' not in form.changed_data:
                        pending = pending.exclude(evento__tipo__in=kinds)
                    pending.update(estado=EntregaNotificacao.Estado.IGNORADA)
                if recipient is None or form.has_changed():
                    record_event('notificacao.editar' if recipient else 'notificacao.criar', actor=request.user)
        except IntegrityError:
            if not DestinatarioNotificacao.objects.filter(email=form.cleaned_data['email']).exclude(pk=pk).exists():
                raise
            form.add_error('email', 'Este e-mail já está cadastrado.')
        else:
            messages.success(request, 'Destinatário e eventos salvos.')
            return redirect(reverse('notificacoes:recipient', args=[saved.pk]) + '#destinatario')
    return render(request, 'inovalab_app/notificacoes/recipients.html', {
        'tab': 'recipients', 'recipients': DestinatarioNotificacao.objects.all(), 'recipient': recipient,
        'form': form, 'event_groups': EVENT_GROUPS, 'selected_events': form['eventos'].value() or [],
    })


@admin_only
@require_POST
@transaction.atomic
def delete_recipient(request, pk):
    EntregaNotificacao.objects.filter(destinatario_id=pk, estado=EntregaNotificacao.Estado.PENDENTE).update(
        estado=EntregaNotificacao.Estado.IGNORADA,
    )
    count, _ = DestinatarioNotificacao.objects.filter(pk=pk).delete()
    if count:
        record_event('notificacao.excluir', actor=request.user)
        messages.success(request, 'Destinatário excluído.')
    return redirect('notificacoes:recipients')


@admin_only
@require_safe
def history(request):
    kind = request.GET.get('evento', '')
    events = EventoNotificacao.objects.prefetch_related('entregas')
    if kind in EVENT_LABELS:
        events = events.filter(tipo=kind)
    page = Paginator(events, 25).get_page(request.GET.get('page'))
    for event in page.object_list:
        event.label = EVENT_LABELS.get(event.tipo, event.tipo)
        deliveries = list(event.entregas.all())
        event.delivery_counts = {
            state.label: count for state in EntregaNotificacao.Estado
            if (count := sum(delivery.estado == state for delivery in deliveries))
        }
    return render(request, 'inovalab_app/notificacoes/history.html', {
        'tab': 'history', 'page_obj': page, 'paginator': page.paginator, 'is_paginated': page.has_other_pages(),
        'event_groups': EVENT_GROUPS, 'selected_kind': kind,
    })


@admin_only
@require_POST
def retry_event(request, pk):
    count = EntregaNotificacao.objects.filter(evento_id=pk, estado=EntregaNotificacao.Estado.FALHOU).update(
        estado=EntregaNotificacao.Estado.PENDENTE, tentativas=0, disponivel_em=timezone.now(),
    )
    if count:
        dispatch_after_commit(pk)
        messages.success(request, 'Envios com falha recolocados na fila.')
    return redirect('notificacoes:history')


@admin_only
@sensitive_post_parameters('senha')
@sensitive_variables()
@require_http_methods(['GET', 'HEAD', 'POST'])
def sender_settings(request):
    sender = RemetenteNotificacao.objects.first()
    form = SenderForm(request.POST if request.method == 'POST' else None,
                      initial={'email': sender.email if sender else ''})
    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email']
        password = form.cleaned_data['senha']
        if getattr(settings, 'INOVALAB_NOTIFICATIONS_SMTP_HOST', 'smtp.gmail.com') == 'smtp.gmail.com':
            password = ''.join(password.split())
        if password:
            try:
                encrypted = cipher().encrypt(password.encode()).decode()
            except SenderUnavailable as error:
                form.add_error('senha', str(error))
            else:
                with transaction.atomic():
                    RemetenteNotificacao.objects.update_or_create(
                        pk=1, defaults={'email': email, 'segredo_cifrado': encrypted},
                    )
                    record_event('notificacao.remetente', actor=request.user)
                    dispatch_after_commit()
        elif not sender or sender.email != email:
            form.add_error('senha', 'Informe a senha de app ao cadastrar ou trocar a conta remetente.')
        if not form.errors:
            messages.success(request, 'Configuração do remetente salva.')
            return redirect('notificacoes:sender')
    return render(request, 'inovalab_app/notificacoes/sender.html', {
        'tab': 'sender', 'sender': sender, 'form': form, 'test_form': TestEmailForm(),
        'smtp_host': getattr(settings, 'INOVALAB_NOTIFICATIONS_SMTP_HOST', 'smtp.gmail.com'),
        'smtp_port': getattr(settings, 'INOVALAB_NOTIFICATIONS_SMTP_PORT', 587),
    })


@admin_only
@require_POST
def test_sender(request):
    form = TestEmailForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Selecione um destinatário ativo para o teste.')
    else:
        try:
            sender = get_sender()
            sender_password(sender)
            send_notification(form.cleaned_data['destinatario'].email, sender)
        except SenderUnavailable as error:
            messages.error(request, str(error))
        except OSError:
            messages.error(request, 'O SMTP não aceitou o teste. Confira a conta remetente, a senha de app e a conexão.')
        else:
            messages.success(request, 'E-mail de teste entregue ao servidor de envio.')
    return redirect('notificacoes:sender')
