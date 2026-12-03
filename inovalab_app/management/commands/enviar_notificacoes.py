from time import sleep

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from inovalab_app.notificacoes.delivery import process_deliveries
from inovalab_app.notificacoes.mail import SenderUnavailable


class Command(BaseCommand):
    help = 'Processa a fila de notificações por e-mail do InovaLab.'

    def add_arguments(self, parser):
        parser.add_argument('--limite', type=int, default=50, help='Quantidade máxima por rodada.')
        parser.add_argument('--continuo', action='store_true', help='Verifica a fila a cada 15 segundos.')

    def handle(self, *args, **options):
        if options['limite'] < 1:
            raise CommandError('Informe um limite positivo.')
        while True:
            close_old_connections()
            try:
                counts = process_deliveries(options['limite'])
            except SenderUnavailable as error:
                if not options['continuo']:
                    raise CommandError(str(error)) from None
                if options['verbosity'] > 1:
                    self.stderr.write(str(error))
            else:
                if any(counts.values()) or not options['continuo']:
                    self.stdout.write(', '.join(f'{state.label}: {count}' for state, count in counts.items()))
            if not options['continuo']:
                return
            sleep(15)
