from django.contrib.auth import get_user_model
from django.utils import timezone

from inovalab_app.notificacoes.events import actor_name, record_event


def _date_time(value):
    return timezone.localtime(value).strftime('%d/%m/%Y às %H:%M') if value else None


def record_booking(kind, booking, actor, *, actor_label=None):
    details = {
        'Agendamento': f'#{booking.pk}',
        'Categoria': booking.categoria_display,
        'Solicitante': booking.criador_nome,
        'Solicitado em': _date_time(booking.criado_em),
        'Situação': 'Cancelado' if booking.cancelado_em else booking.get_situacao_display(),
    }
    if booking.categoria == 'servico':
        details.update({'Serviço': booking.servico.titulo, 'Prazo': _date_time(booking.servico.prazo),
                        'Descrição': booking.servico.descricao})
    else:
        details.update({'Início': _date_time(booking.inicio), 'Término': _date_time(booking.fim)})
        if booking.categoria == 'visita':
            details['Quantidade de pessoas'] = booking.quantidade_pessoas
            if booking.realizada_em:
                details['Realização'] = _date_time(booking.realizada_em)
        else:
            details['Equipamento'] = booking.objeto_nome
    if booking.observacoes:
        details['Observações'] = booking.observacoes
    record_event(kind, actor=actor, actor_label=actor_label, details=details)


def record_task(action, task, actor, before, after):
    kinds = {
        'criar': 'tarefa.criar', 'editar': 'tarefa.editar', 'excluir': 'tarefa.excluir',
        'iniciar': 'tarefa.iniciar', 'enviar': 'tarefa.avaliar', 'aprovar': 'tarefa.concluir',
        'recusar': 'tarefa.recusar', 'reabrir': 'tarefa.reabrir',
    }
    kind = kinds.get(action)
    if action == 'alterar_status':
        kind = {
            'demanda': 'tarefa.status', 'criacao': 'tarefa.iniciar',
            'avaliacao': 'tarefa.avaliar', 'concluido': 'tarefa.concluir',
        }[task.status]
    if action == 'editar' and before == after:
        return
    details = {'Tarefa': f'#{task.pk}', 'Descrição': task.descricao,
               'Status': task.get_status_display(), 'Responsáveis': task.responsaveis_nomes}
    if task.prazo:
        details['Prazo'] = _date_time(task.prazo)
    record_event(kind, actor=actor, details=details)
    previous, current = (set(snapshot.get('responsaveis', [])) for snapshot in (before, after))
    for ids, event, label in (
        (current - previous, 'tarefa.atribuir', 'Atribuída a'),
        (previous - current, 'tarefa.desatribuir', 'Removidos da tarefa'),
    ):
        if ids:
            users = get_user_model().objects.filter(pk__in=ids).order_by('pk')
            record_event(event, actor=actor, details={**details, label: ', '.join(actor_name(user) for user in users)})
    if action == 'editar':
        for field, event in (('equipamentos', 'tarefa.equipamentos'), ('materiais_gastos', 'tarefa.materiais')):
            if before[field] != after[field]:
                record_event(event, actor=actor, details=details)
    if before.get('status') == 'concluido' and task.status != 'concluido' and action != 'reabrir':
        record_event('tarefa.reabrir', actor=actor, details=details)


def record_catalog_change(domain, instance, actor, action, changed_fields=()):
    name = instance.titulo if domain == 'banner' else instance.nome
    details = {'Registro': f'#{instance.pk}', 'Nome': name, 'Status': instance.get_status_display()}
    if domain == 'material':
        details.update({'Categoria': instance.categoria, 'Quantidade': f'{instance.quantidade} {instance.unidade}'})
    record_event(f'{domain}.{action}', actor=actor, details=details)
    if action == 'editar':
        if 'status' in changed_fields:
            record_event(f'{domain}.status', actor=actor, details=details)
        if domain == 'material' and {'quantidade', 'unidade'}.intersection(changed_fields):
            record_event('material.quantidade', actor=actor, details=details)
