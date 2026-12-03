from urllib.parse import urljoin, urlsplit

from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from accounts.policies import can_access_panel, is_business_admin, is_technical_admin
from accounts.forms import ProfileForm
from accounts.models import User
from accounts.remote_forms import AgroHubLoginForm
from accounts.remote_views import remote_profile
from accounts.photos import profile_photo_response
from inovalab_app.notificacoes.events import record_event


class AccountLoginView(LoginView):
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True
    authentication_form = AgroHubLoginForm

    def form_valid(self, form):
        response = super().form_valid(form)
        record_event('conta.entrar', actor=self.request.user)
        return response

    def get_success_url(self):
        if not can_access_panel(self.request.user):
            target = self.get_redirect_url()
            if target and (urlsplit(target).path.startswith('/agenda/meus/')
                           or urlsplit(target).path in (reverse('agenda:visit-list'),
                                                       reverse('agenda:create'), reverse('agenda:visit-create'))):
                return target
            return reverse('conteudo:inicio')
        destination = super().get_success_url()
        # Keep Django's host/scheme validation, then prevent returns to either entry.
        path = urlsplit(urljoin(self.request.build_absolute_uri(), destination)).path
        if path in (reverse('accounts:login'), reverse('accounts:login-alias')):
            return self.get_default_redirect_url()
        return destination


class AccountLogoutView(LogoutView):
    def post(self, request, *args, **kwargs):
        actor = request.user if request.user.is_authenticated else None
        response = super().post(request, *args, **kwargs)
        if actor is not None:
            record_event('conta.sair', actor=actor)
        return response


@never_cache
@login_required
@require_http_methods(['GET', 'POST'])
def home(request: HttpRequest) -> HttpResponse:
    if request.user.agrohub_id is not None:
        return remote_profile(request)
    form = ProfileForm(request.POST if request.method == 'POST' else None,
                       request.FILES if request.method == 'POST' else None, instance=request.user)
    if request.method == 'POST' and form.is_valid():
        try:
            with transaction.atomic():
                form.save(commit=False).save(update_fields=['username', 'first_name', 'last_name', 'foto'])
                if set(form.changed_data) - {'foto'}:
                    record_event('conta.editar', actor=request.user)
                if 'foto' in form.changed_data:
                    record_event('conta.foto', actor=request.user)
        except IntegrityError:
            form.add_error('username', 'Este nome de usuário já está em uso. Escolha outro.')
        else:
            messages.success(request, 'Perfil atualizado com sucesso.')
            return redirect('accounts:home')
    return render(request, 'accounts/home.html', {
        'is_business_admin': is_business_admin(request.user),
        'profile_base_template': 'inovalab_app/catalogo/base.html' if can_access_panel(request.user)
                                else 'accounts/public_profile_base.html',
        'form': form,
    })


@never_cache
@login_required
@require_safe
def profile_photo(request, pk):
    if request.user.pk != pk and not is_technical_admin(request.user):
        raise PermissionDenied
    user = get_object_or_404(User, pk=pk)
    return profile_photo_response(user)
