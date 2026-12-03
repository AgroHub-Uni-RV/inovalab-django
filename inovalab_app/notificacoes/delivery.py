from datetime import timedelta

from django.db.models import F, Q
from django.utils import timezone

from inovalab_app.notificacoes.mail import SenderUnavailable, get_sender, send_notification, sender_password
from inovalab_app.notificacoes.models import AssinaturaNotificacao, EntregaNotificacao


MAX_ATTEMPTS = 4
CLAIM_DURATION = timedelta(minutes=5)
State = EntregaNotificacao.Estado


def delivery_scope(event_id=None):
    deliveries = EntregaNotificacao.objects.all()
    return deliveries if event_id is None else deliveries.filter(evento_id=event_id)


def process_deliveries(limit, *, event_id=None):
    sender = get_sender()
    sender_password(sender)
    now = timezone.now()
    due = delivery_scope(event_id).filter(disponivel_em__lte=now)
    due.filter(estado=State.PROCESSANDO, tentativas__gte=MAX_ATTEMPTS).update(estado=State.FALHOU)
    ready = due.filter(Q(estado=State.PENDENTE) | Q(estado=State.PROCESSANDO, tentativas__lt=MAX_ATTEMPTS))
    candidates = list(ready.order_by('disponivel_em', 'pk').values_list('pk', 'tentativas')[:limit])
    counts = {State.ENVIADA: 0, State.PENDENTE: 0, State.FALHOU: 0, State.IGNORADA: 0}
    for delivery_id, attempts in candidates:
        claim = ready.filter(pk=delivery_id, tentativas=attempts)
        if not claim.update(estado=State.PROCESSANDO, tentativas=F('tentativas') + 1,
                            disponivel_em=timezone.now() + CLAIM_DURATION):
            continue
        owned = EntregaNotificacao.objects.filter(pk=delivery_id, estado=State.PROCESSANDO, tentativas=attempts + 1)
        delivery = owned.select_related('evento').get()
        subscribed = AssinaturaNotificacao.objects.filter(
            tipo=delivery.evento.tipo, destinatario_id=delivery.destinatario_id,
            destinatario__email=delivery.email, destinatario__ativo=True,
        ).exists()
        if not subscribed:
            state = State.IGNORADA
            owned.update(estado=state)
        else:
            try:
                send_notification(delivery.email, sender, event=delivery.evento, message_id=delivery.mensagem_id)
            except SenderUnavailable:
                owned.update(estado=State.PENDENTE, tentativas=attempts, disponivel_em=timezone.now())
                raise
            except OSError:
                state = State.FALHOU if delivery.tentativas >= MAX_ATTEMPTS else State.PENDENTE
                owned.update(estado=state, disponivel_em=timezone.now() + timedelta(minutes=2**attempts))
            else:
                state = State.ENVIADA
                owned.update(estado=state, enviada_em=timezone.now())
        counts[state] += 1
    return counts
