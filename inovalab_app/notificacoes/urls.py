from django.urls import path

from inovalab_app.notificacoes import views


app_name = 'notificacoes'
urlpatterns = [
    path('', views.recipients, name='recipients'),
    path('destinatarios/<int:pk>/', views.recipients, name='recipient'),
    path('destinatarios/<int:pk>/excluir/', views.delete_recipient, name='delete'),
    path('historico/', views.history, name='history'),
    path('historico/<int:pk>/reagendar/', views.retry_event, name='retry'),
    path('envio/', views.sender_settings, name='sender'),
    path('envio/testar/', views.test_sender, name='test'),
]
