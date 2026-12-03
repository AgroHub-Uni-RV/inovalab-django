from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group
from django.db import transaction

from accounts.models import User
from accounts.policies import is_technical_admin
from inovalab_app.notificacoes.events import record_event


class TechnicalAdminPermissions:
    """Account and privilege management is reserved to technical administrators."""

    def has_module_permission(self, request):
        return is_technical_admin(request.user)

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return self.has_module_permission(request)

    def has_change_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_delete_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def record_change(self, request, obj, action):
        domain = 'conta.admin_' if isinstance(obj, User) else 'grupo.'
        record_event(domain + action, actor=request.user, details={'Registro': f'#{obj.pk}'})

    def log_addition(self, request, obj, message):
        self.record_change(request, obj, 'criar')
        return super().log_addition(request, obj, message)

    def log_change(self, request, obj, message):
        if message:
            self.record_change(request, obj, 'editar')
        return super().log_change(request, obj, message)

    @transaction.atomic
    def delete_model(self, request, obj):
        self.record_change(request, obj, 'excluir')
        super().delete_model(request, obj)

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        for obj in queryset:
            self.record_change(request, obj, 'excluir')
        super().delete_queryset(request, queryset)


@admin.register(User)
class TechnicalUserAdmin(TechnicalAdminPermissions, UserAdmin):
    pass


admin.site.unregister(Group)


@admin.register(Group)
class TechnicalGroupAdmin(TechnicalAdminPermissions, GroupAdmin):
    pass


admin.site.site_header = 'InovaLab — Administração'
admin.site.site_title = 'InovaLab'
admin.site.index_title = 'Administração de contas'
