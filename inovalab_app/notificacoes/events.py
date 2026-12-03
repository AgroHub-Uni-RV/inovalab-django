from django.db import transaction

from inovalab_app.notificacoes.catalog import EVENT_LABELS
from inovalab_app.notificacoes.dispatch import dispatch_after_commit
from inovalab_app.notificacoes.models import AssinaturaNotificacao, EntregaNotificacao, EventoNotificacao


def actor_name(actor):
    if actor is not None and actor.is_authenticated:
        return (actor.get_full_name() or actor.get_username())[:254]
    return ''


@transaction.atomic
def record_event(kind, *, actor=None, actor_label=None, details=None):
    if kind not in EVENT_LABELS:
        raise ValueError(f'Evento de notificação desconhecido: {kind}')
    event = EventoNotificacao.objects.create(tipo=kind, ator=actor_name(actor) if actor_label is None else actor_label[:254],
                                             dados=details or {})
    subscriptions = AssinaturaNotificacao.objects.filter(tipo=kind, destinatario__ativo=True).values_list(
        'destinatario_id', 'destinatario__email')
    queued = EntregaNotificacao.objects.bulk_create([
        EntregaNotificacao(evento=event, destinatario_id=recipient_id, email=email)
        for recipient_id, email in subscriptions
    ])
    if queued:
        dispatch_after_commit(event.pk)
    return event
