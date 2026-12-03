from django.contrib import admin
from django.db import transaction
from django.utils import timezone

from inovalab_app.models import (AgendaEquipamento, AgendaServico, AgendaVisita, Banner,
                                Equipamento, EventoAgendamento, EventoTarefa, Material, Servico, Tarefa)
from inovalab_app.notificacoes.business_events import record_booking, record_catalog_change

for model in (EventoTarefa, EventoAgendamento):
    admin.site.register(model)


class ActivityAdmin(admin.ModelAdmin):
    def record_change(self, request, obj, action, changed_fields=()):
        if isinstance(obj, (AgendaServico, AgendaVisita)):
            record_booking('agenda.' + action, obj, request.user)
        else:
            domain = {Material: 'material', Banner: 'banner', Equipamento: 'equipamento'}[type(obj)]
            record_catalog_change(domain, obj, request.user, action, changed_fields)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change or form.changed_data:
            self.record_change(request, obj, 'editar' if change else 'criar', form.changed_data)
        if not change and isinstance(obj, AgendaVisita) and obj.situacao == 'confirmado':
            self.record_change(request, obj, 'confirmar')

    @transaction.atomic
    def delete_model(self, request, obj):
        self.record_change(request, obj, 'excluir')
        super().delete_model(request, obj)

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        for obj in queryset:
            self.record_change(request, obj, 'excluir')
        super().delete_queryset(request, queryset)


admin.site.register((Material, AgendaVisita, Banner), ActivityAdmin)


@admin.register(AgendaServico)
class ServiceBookingAdmin(ActivityAdmin):
    def has_add_permission(self, request):
        # Native creation/confirmation must include a task and both audit trails.
        return False


@admin.register(Equipamento)
class EquipmentAdmin(ActivityAdmin):
    def get_queryset(self, request):
        return super().get_queryset(request).filter(excluido_em__isnull=True)

    @transaction.atomic
    def delete_model(self, request, obj):
        if Equipamento.objects.filter(pk=obj.pk, excluido_em__isnull=True).update(excluido_em=timezone.now()):
            self.record_change(request, obj, 'excluir')

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        for obj in queryset:
            self.delete_model(request, obj)

    def get_deleted_objects(self, objs, request):
        # Logical deletion changes only these rows; protected references survive.
        objects = list(objs)
        return ([str(obj) for obj in objects],
                {self.model._meta.verbose_name_plural: len(objects)}, set(), [])


@admin.register(Tarefa)
class TaskAdmin(admin.ModelAdmin):
    """Operational writes go through the task workflow, including its audit trail."""
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
