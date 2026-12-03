import os
from math import ceil

from django.apps import apps
from vercel.queue import RetryAfter, subscribe

from inovalab_app.notificacoes.dispatch import TOPIC


@subscribe(topic=TOPIC, max_concurrency=1)
def process_notifications(payload):
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'setup.settings')
    if not apps.ready:
        import django
        django.setup()

    from django.conf import settings
    from django.db import close_old_connections
    from django.utils import timezone

    from inovalab_app.notificacoes.delivery import delivery_scope, process_deliveries, State
    from inovalab_app.notificacoes.mail import SenderUnavailable

    if not getattr(settings, 'INOVALAB_NOTIFICATIONS_VERCEL', False):
        return
    event_id = payload.get('evento') if isinstance(payload, dict) else None
    close_old_connections()
    try:
        process_deliveries(5, event_id=event_id)
        next_delivery = delivery_scope(event_id).filter(estado__in=(State.PENDENTE, State.PROCESSANDO)).order_by(
            'disponivel_em',
        ).values_list('disponivel_em', flat=True).first()
        if next_delivery:
            raise RetryAfter(max(5, ceil((next_delivery - timezone.now()).total_seconds())))
    except SenderUnavailable:
        # Salvar o remetente dispara uma nova rodada. O agendamento também
        # volta a consultar as entregas que ficaram no banco.
        return
    finally:
        close_old_connections()
