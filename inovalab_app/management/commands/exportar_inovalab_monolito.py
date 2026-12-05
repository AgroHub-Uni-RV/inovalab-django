import json
from datetime import datetime, time
from pathlib import Path

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core import serializers
from django.core.serializers.json import DjangoJSONEncoder
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class TransferEncoder(DjangoJSONEncoder):
    def default(self, value):
        if isinstance(value, (datetime, time)):
            return value.isoformat()
        return super().default(value)


class Command(BaseCommand):
    help = 'Exporta o InovaLab independente e o mapa inicial de contas para o monólito.'

    def add_arguments(self, parser):
        parser.add_argument('arquivo', type=Path)

    def handle(self, *args, **options):
        user_model = get_user_model()
        if user_model._meta.label_lower != 'accounts.user':
            raise CommandError('Execute a exportação na instalação independente do InovaLab.')
        # A pausa de escrita e dos workers mantém todas as tabelas na mesma revisão do corte.
        with transaction.atomic():
            rows = [obj for model in apps.get_app_config('inovalab_app').get_models()
                    for obj in model._base_manager.order_by('pk').iterator()]
            accounts = dict(user_model.objects.exclude(agrohub_id__isnull=True)
                            .values_list('pk', 'agrohub_id'))
            data = serializers.serialize('json', rows, cls=TransferEncoder, ensure_ascii=False)
        bundle = {'formato': 1, 'usuarios': accounts, 'registros': json.loads(data)}
        with options['arquivo'].open('x', encoding='utf-8') as destination:
            json.dump(bundle, destination, ensure_ascii=False)
        self.stdout.write(self.style.SUCCESS(f'{len(rows)} registros exportados.'))
