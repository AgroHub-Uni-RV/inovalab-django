from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from inovalab_app.adapters.host import HostServiceError, send_contact
from inovalab_app.conteudo.contact_forms import ContactForm
from inovalab_app.conteudo.institutional_content import ABOUT_TIMELINE, INOVALAB_STATS, REGULATION_SECTIONS, SERVICES, TEAM_MEMBERS
from inovalab_app.conteudo.functioning_calendar import functioning_calendar_months
from inovalab_app.conteudo.selectors import published_banners
from inovalab_app.conteudo.public_events import public_events_context
from inovalab_app.catalogo.models import Equipamento
from inovalab_app.catalogo.views import equipment_photo_response
from inovalab_app.notificacoes.events import record_event


def _page(request, template, local, **extra):
    banner = published_banners(local).first() if local in ('home', 'sobre') else None
    hero = {'image': {'url': reverse('conteudo:image', args=[banner.pk])},
            'title': banner.titulo, 'alt_text': banner.texto_alternativo} if banner else None
    return render(request, 'inovalab_app/conteudo/institucional/'+template+'.html', {
        'local': local, 'hero_banner': hero,
        'inovalab_stats': INOVALAB_STATS,
        'featured_equipment': Equipamento.objects.filter(excluido_em__isnull=True).defer('foto_webp', 'foto_miniatura_webp'),
        'about_timeline': ABOUT_TIMELINE, 'team_members': TEAM_MEMBERS, 'services': SERVICES,
        **extra,
    })


@never_cache
@require_safe
def inicio(request):
    return _page(request, 'home', 'home', **public_events_context())


@require_safe
def equipment_photo(request, pk):
    equipment = get_object_or_404(Equipamento.objects.defer('foto_miniatura_webp'), pk=pk, excluido_em__isnull=True)
    if not equipment.foto:
        from django.http import Http404
        raise Http404
    return equipment_photo_response(equipment)


@never_cache
@require_safe
def sobre(request):
    return _page(request, 'about', 'sobre')


@never_cache
@require_safe
def servicos(request):
    return _page(request, 'programs', 'servicos')


@never_cache
@require_safe
def regimento(request):
    return _page(request, 'regulation', 'regimento', regulation_sections=REGULATION_SECTIONS)


@never_cache
@require_safe
def calendario_funcionamento(request):
    return _page(request, 'functioning_calendar', 'calendario', calendar_months=functioning_calendar_months())


@never_cache
@require_http_methods(['GET', 'POST'])
def contato(request):
    initial = {}
    if request.user.is_authenticated:
        initial = {'nome': request.user.get_full_name() or request.user.username, 'email': request.user.email}
    form = ContactForm(request.POST if request.method == 'POST' else None, initial=initial)
    response_status = 200
    if request.method == 'POST':
        response_status = 400
        if form.is_valid():
            payload = {name: form.cleaned_data[name] for name in ('nome', 'email', 'telefone', 'mensagem')}
            payload.update(site_code='inovalab', assunto='Contato pelo site InovaLab')
            try:
                result = send_contact(payload)
                if type(result.get('id')) is not int or result['id'] <= 0:
                    raise HostServiceError()
            except HostServiceError as error:
                added = False
                for name, errors in error.errors.items():
                    if name in ('nome', 'email', 'telefone', 'mensagem') and errors:
                        form.add_error(name, errors)
                        added = True
                if not added:
                    form.add_error(None, 'Não foi possível confirmar o recebimento da mensagem. '
                                   'Se o problema persistir, entre em contato por telefone ou e-mail.')
                response_status = 400 if error.status in (400, 422) else 429 if error.status == 429 else 503
            else:
                record_event('contato.criar', details={'Protocolo do contato': result['id']})
                messages.success(request, 'Mensagem recebida pelo InovaLab. Nossa equipe retornará em breve.')
                return redirect('conteudo:contato')
    for field in form:
        if field.errors:
            field.field.widget.attrs.update({'aria-invalid': 'true',
                                             'aria-describedby': field.id_for_label+'_error'})
    response = _page(request, 'contact', 'contato', contact_form=form)
    response.status_code = response_status
    return response
