from uuid import uuid4

from django.db import models
from django.utils import timezone


class DestinatarioNotificacao(models.Model):
    email = models.EmailField(unique=True)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ['email']

    def __str__(self):
        return self.email


class AssinaturaNotificacao(models.Model):
    destinatario = models.ForeignKey(DestinatarioNotificacao, on_delete=models.CASCADE, related_name='assinaturas')
    tipo = models.CharField(max_length=48)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['destinatario', 'tipo'], name='notificacao_assinatura_unica')]
        indexes = [models.Index(fields=['tipo'], name='notificacao_assinatura_tipo')]


class RemetenteNotificacao(models.Model):
    # O painel mantém uma única conta remetente para o InovaLab.
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    email = models.EmailField()
    segredo_cifrado = models.TextField(editable=False)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name='notificacao_remetente_unico')]


class EventoNotificacao(models.Model):
    tipo = models.CharField(max_length=48)
    ator = models.CharField(max_length=254, blank=True)
    dados = models.JSONField(default=dict)
    instante = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-id']
        indexes = [models.Index(fields=['tipo', '-id'], name='notificacao_evento_tipo')]


class EntregaNotificacao(models.Model):
    class Estado(models.TextChoices):
        PENDENTE = 'pendente', 'Pendente'
        PROCESSANDO = 'processando', 'Em processamento'
        ENVIADA = 'enviada', 'Enviada'
        FALHOU = 'falhou', 'Falhou'
        IGNORADA = 'ignorada', 'Ignorada'

    evento = models.ForeignKey(EventoNotificacao, on_delete=models.CASCADE, related_name='entregas')
    destinatario = models.ForeignKey(DestinatarioNotificacao, on_delete=models.SET_NULL, null=True)
    email = models.EmailField()
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.PENDENTE)
    tentativas = models.PositiveSmallIntegerField(default=0)
    disponivel_em = models.DateTimeField(default=timezone.now)
    enviada_em = models.DateTimeField(null=True)
    mensagem_id = models.UUIDField(default=uuid4, editable=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['evento', 'email'], name='notificacao_entrega_unica')]
        indexes = [models.Index(fields=['estado', 'disponivel_em'], name='notificacao_entrega_fila')]
