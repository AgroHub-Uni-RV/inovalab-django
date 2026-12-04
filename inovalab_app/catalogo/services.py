from collections.abc import Mapping
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from inovalab_app.adapters.host import is_business_admin
from inovalab_app.catalogo.models import Equipamento
from inovalab_app.catalogo.equipment_photos import encode_equipment_photo
from inovalab_app.notificacoes.business_events import record_catalog_change
from inovalab_app.notificacoes.events import record_event


PUBLIC_FIELDS = {
    Equipamento: ('nome', 'descricao', 'foto', 'status'),
}


@transaction.atomic
def save_entry(*, actor, model, data: Mapping, instance=None):
    """Authorize, validate and persist public catalog fields for web and API."""
    if not is_business_admin(actor):
        raise PermissionDenied('Somente administradores do laboratório podem manter o catálogo.')
    if model is not Equipamento:
        raise ValidationError('Serviços são definidos por solicitação de agendamento.')
    unknown = set(data) - set(PUBLIC_FIELDS[model])
    if unknown:
        raise ValidationError({field: 'Este campo não pode ser alterado.' for field in unknown})
    if instance is not None and not isinstance(instance, model):
        raise ValueError('O cadastro não pertence ao modelo informado.')
    entry = get_object_or_404(model.objects.select_for_update(), pk=instance.pk, excluido_em__isnull=True) if instance is not None else model()
    before = {field: getattr(entry, field) for field in ('nome', 'descricao', 'status')}
    previous_photo = entry.foto.name
    for field, value in data.items():
        if model is Equipamento and field == 'foto':
            if value is False or value == '':
                entry.foto = ''
                entry.foto_webp = b''
                entry.foto_miniatura_webp = b''
            elif value is not None and not getattr(value, '_committed', False):
                entry.foto_webp, entry.foto_miniatura_webp = encode_equipment_photo(value)
                entry.foto = f'banco/{uuid4().hex}.webp'
        else:
            setattr(entry, field, value)
    if isinstance(entry.nome, str):
        entry.nome = entry.nome.strip()
    entry.full_clean()
    entry.save()
    changed_fields = {field for field, value in before.items() if value != getattr(entry, field)}
    if instance is None:
        record_catalog_change('equipamento', entry, actor, 'criar')
    elif changed_fields or previous_photo != entry.foto.name:
        record_catalog_change('equipamento', entry, actor, 'editar', changed_fields)
    return entry


@transaction.atomic
def delete_equipment(*, actor, equipment_id):
    if not is_business_admin(actor):
        raise PermissionDenied('Somente administradores do laboratório podem excluir equipamentos.')
    equipment = get_object_or_404(Equipamento.objects.select_for_update(), pk=equipment_id)
    if equipment.excluido_em is None:
        equipment.excluido_em = timezone.now()
        equipment.save(update_fields=['excluido_em'])
        record_catalog_change('equipamento', equipment, actor, 'excluir')
    return equipment


@transaction.atomic
def restore_default_equipment(*, actor):
    if not is_business_admin(actor):
        raise PermissionDenied('Somente administradores podem restaurar os equipamentos padrão.')
    from inovalab_app.catalogo.initial_resources import seed_initial_resources
    created = seed_initial_resources(Equipamento, restore=True)
    record_event('equipamento.restaurar', actor=actor)
    return created
