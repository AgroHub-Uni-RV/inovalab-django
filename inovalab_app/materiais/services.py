from django.core.exceptions import PermissionDenied, ValidationError
from django.db import OperationalError, transaction
from django.shortcuts import get_object_or_404

from inovalab_app.adapters.host import is_business_admin
from inovalab_app.materiais.models import Material
from inovalab_app.notificacoes.business_events import record_catalog_change
from inovalab_app.shared.database import is_sqlite_busy


PUBLIC_FIELDS = ('nome', 'categoria', 'quantidade', 'unidade', 'status', 'fonte')


class MaterialConflict(Exception):
    """A correction cannot overwrite a newer version of the material."""


def save_material(*, actor, data, material_id=None, expected_version=None):
    if not is_business_admin(actor):
        raise PermissionDenied('Somente administradores do laboratório podem manter materiais.')
    unknown = set(data) - set(PUBLIC_FIELDS)
    if unknown:
        raise ValidationError({field: 'Este campo não pode ser alterado.' for field in unknown})
    material = get_object_or_404(Material, pk=material_id) if material_id is not None else Material()
    before = {field: getattr(material, field) for field in PUBLIC_FIELDS}
    if material_id is not None:
        if type(expected_version) is not int or not 1 <= expected_version <= 9223372036854775806:
            raise ValidationError({'versao': 'Informe a versão inteira positiva do material.'})
        if material.versao != expected_version:
            raise MaterialConflict('O material foi alterado. Atualize a página antes de tentar novamente.')
        material.versao = expected_version + 1
    for field, value in data.items():
        setattr(material, field, value)
    material.full_clean()
    try:
        with transaction.atomic():
            if material_id is None:
                material.save()
                record_catalog_change('material', material, actor, 'criar')
            else:
                # A conditional UPDATE atomically chooses the winner before recording the event.
                values = {field: getattr(material, field) for field in PUBLIC_FIELDS}
                changed = Material.objects.filter(pk=material.pk, versao=expected_version).update(
                    **values, versao=material.versao,
                )
                if not changed:
                    raise MaterialConflict('O material foi alterado. Atualize a página antes de tentar novamente.')
                changed_fields = {field for field, value in values.items() if value != before[field]}
                if changed_fields:
                    record_catalog_change('material', material, actor, 'editar', changed_fields)
    except OperationalError as error:
        if is_sqlite_busy(error):
            raise MaterialConflict('O estoque está sendo alterado. Atualize a página e tente novamente.') from error
        raise
    return material
