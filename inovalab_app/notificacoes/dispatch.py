import logging

from django.conf import settings
from django.db import transaction


TOPIC = 'inovalab-notificacoes'
logger = logging.getLogger(__name__)


def dispatch_after_commit(event_id=None):
    if getattr(settings, 'INOVALAB_NOTIFICATIONS_VERCEL', False):
        transaction.on_commit(lambda: _publish(event_id), robust=True)


def _publish(event_id):
    from vercel.queue.sync import QueueClient, QueueError

    try:
        QueueClient(timeout=3, region='iad1').send(TOPIC, {'evento': event_id})
    except (OSError, QueueError):
        logger.warning('A fila da Vercel não respondeu. As entregas permanecem no banco.')
