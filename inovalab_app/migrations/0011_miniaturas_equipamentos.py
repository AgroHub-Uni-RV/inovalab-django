from io import BytesIO

from PIL import Image
from django.core.exceptions import SuspiciousFileOperation
from django.db import migrations, models

from inovalab_app.catalogo.equipment_photos import encode_equipment_thumbnail


def populate_thumbnails(apps, schema_editor):
    Equipment = apps.get_model('inovalab_app', 'Equipamento')
    pending = Equipment.objects.using(schema_editor.connection.alias).exclude(foto='').filter(foto_miniatura_webp=b'')
    for entry in pending.only('foto', 'foto_webp').iterator(chunk_size=16):
        try:
            if entry.foto_webp:
                thumbnail = encode_equipment_thumbnail(BytesIO(entry.foto_webp))
            elif not entry.foto.name.startswith('banco/'):
                with entry.foto.open('rb') as source:
                    thumbnail = encode_equipment_thumbnail(source)
            else:
                continue
        except (OSError, ValueError, Image.DecompressionBombError, SuspiciousFileOperation):
            # Keep the original reference even if the legacy file cannot be read.
            continue
        pending.filter(pk=entry.pk, foto=entry.foto.name).update(foto_miniatura_webp=thumbnail)


class Migration(migrations.Migration):
    dependencies = [
        ('inovalab_app', '0010_notificacoes_email'),
    ]

    operations = [
        migrations.AddField(
            model_name='equipamento',
            name='foto_miniatura_webp',
            field=models.BinaryField(blank=True, db_default=b'', default=bytes, editable=False),
        ),
        migrations.RunPython(populate_thumbnails, migrations.RunPython.noop),
    ]
