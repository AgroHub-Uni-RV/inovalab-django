from django import forms

from inovalab_app.notificacoes.catalog import EVENT_LABELS
from inovalab_app.notificacoes.models import DestinatarioNotificacao


class RecipientForm(forms.ModelForm):
    eventos = forms.MultipleChoiceField(choices=EVENT_LABELS.items(), required=False)

    class Meta:
        model = DestinatarioNotificacao
        fields = ('email', 'ativo')
        labels = {'email': 'E-mail do destinatário', 'ativo': 'Receber notificações'}

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if DestinatarioNotificacao.objects.filter(email=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Este e-mail já está cadastrado.')
        return email


class SenderForm(forms.Form):
    email = forms.EmailField(label='E-mail da conta remetente', max_length=254)
    senha = forms.CharField(label='Senha de app', required=False, max_length=512,
                            widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))

    def clean_email(self):
        return self.cleaned_data['email'].lower()


class TestEmailForm(forms.Form):
    destinatario = forms.ModelChoiceField(
        label='Destinatário do teste', queryset=DestinatarioNotificacao.objects.filter(ativo=True),
        empty_label='Selecione um destinatário',
    )
