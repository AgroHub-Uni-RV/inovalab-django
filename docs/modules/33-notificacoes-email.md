# Notificações por e-mail

**Notificações** aparece entre Infraestrutura e Perfil para administradores ativos. O painel permite cadastrar, editar, pausar e excluir destinatários. Cada endereço tem sua própria seleção de eventos, com atalhos para marcar ou desmarcar todas as opções disponíveis. A aba Histórico de eventos mostra a atividade registrada desde a instalação, mesmo quando ninguém assina o evento. É possível filtrar pelo tipo de evento, consultar os destinatários e resultados de cada envio e recolocar falhas na fila.

## Eventos registrados

- **Agendamentos** incluem criação, edição, confirmação, recusa, cancelamento, realização de visitas e exclusão pelo Django admin. Mudanças de tarefas também registram o início, a conclusão e a reabertura da execução de serviços. As mensagens trazem solicitante, data do pedido, situação e os dados de visita ou serviço, como horário, quantidade de pessoas, prazo, descrição e observações.
- **Tarefas** incluem criação, edição, atribuição e remoção de responsáveis, mudanças de equipamentos ou materiais, transições de status e exclusão.
- **Estoque, infraestrutura e banners** incluem os cadastros, edições, mudanças de quantidade ou status, exclusões e restauração dos equipamentos padrão. A exclusão de material é registrada no fluxo existente do Django admin.
- **Contas, contato e notificações** incluem cadastro, mudança de perfil ou foto, entrada e saída, redefinição de senha concluída, administração técnica de contas e grupos, recebimento de contato e alterações no próprio módulo. Registros de contato levam o protocolo. Eventos de conta e configuração guardam apenas os dados necessários para identificar a operação.

O catálogo acompanha ações concluídas do sistema. Navegação, tentativas recusadas, sincronizações automáticas com o AgroHub e estados calculados apenas pela passagem do tempo ficam fora do histórico. Os e-mails e o histórico omitem credenciais do sistema, documentos de identidade das contas, conteúdo das mensagens de contato e arquivos de imagem. Quando uma ação gera mais de um evento selecionado, como criar e atribuir uma tarefa, cada evento gera seu próprio e-mail.

## Conta remetente e execução

1. Aplique `python manage.py migrate`. A migração `0010_notificacoes_email` adiciona as tabelas do módulo.
2. Defina `INOVALAB_NOTIFICATIONS_KEY` no ambiente que atende ao painel e no ambiente que processa a fila. Use a mesma chave persistente nos dois. Gere uma chave exclusiva com `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` e mantenha-a junto aos segredos do ambiente. Em desenvolvimento, o projeto lê `.env.local`. A troca da chave exige salvar novamente a senha de app.
3. Cadastre pelo menos um destinatário. Em **Configuração de envio**, preencha o endereço remetente e cole a senha de app. O campo começa vazio, inclusive na edição. Envie um teste a um dos destinatários ativos.
4. Na Vercel, o envio em produção usa uma fila privada. Cada ação com destinatários chama o processador após o commit do banco. O agendamento `recuperar-notificacoes` verifica pendências a cada 30 minutos para recuperar falhas na publicação. Fora da Vercel, mantenha `python manage.py enviar_notificacoes --continuo` em um processo supervisionado com o mesmo banco ou chame `python manage.py enviar_notificacoes --limite 50` periodicamente.

O padrão é `smtp.gmail.com:587` com STARTTLS. O Google exige verificação em duas etapas para gerar uma senha de app e algumas contas podem ter essa opção desabilitada. Outro servidor SMTP com STARTTLS pode ser definido por `INOVALAB_NOTIFICATIONS_SMTP_HOST` e `INOVALAB_NOTIFICATIONS_SMTP_PORT`. A senha de app é criptografada no banco. O painel nunca devolve o valor armazenado ao navegador. [Ajuda do Google sobre senhas de app](https://support.google.com/accounts/answer/185833?hl=pt-BR)

## Entrega e recuperação

A atividade local e as entregas correspondentes entram na mesma transação. Cada entrega usa um único destinatário no campo Para. As falhas de comunicação têm até quatro tentativas com intervalo crescente. Pausar, alterar o endereço, remover um evento da seleção ou excluir o destinatário invalida as entregas pendentes afetadas. A fila confere a assinatura novamente antes de enviar. O histórico distingue eventos sem destinatários e envios pendentes, em processamento, aceitos pelo SMTP, com falha ou ignorados.

Se houver interrupção depois de o SMTP aceitar a mensagem e antes de o banco registrar o resultado, uma nova tentativa pode entregar a mensagem outra vez. O identificador da mensagem é preservado em todas as tentativas. O teste no painel verifica o SMTP imediatamente e a entrega foi validada em desenvolvimento com um backend de teste.

## Verificação

- `venv/Scripts/python.exe manage.py test --noinput` passou com 675 testes.
- `manage.py check`, `manage.py makemigrations --check --dry-run` e `manage.py check_inovalab_upgrade` passaram.
- Chromium em 360, 768 e 1366 px cobriu destinatários, opções independentes, senha oculta, teste de envio, histórico, equipe sem acesso e formulários sem JavaScript.
- A migração `0010` foi aplicada ao SQLite local depois de validar o backup. A chave de criptografia local está em `.env.local`. O aceite do SMTP com uma conta real e a ativação do processador no ambiente de destino permanecem pendentes.
