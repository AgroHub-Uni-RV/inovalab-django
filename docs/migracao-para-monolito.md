# Diretrizes para a futura migração ao monólito UniRV

Em 04/12/2026, o responsável autorizou a incorporação deste sistema ao `AgroHub-Uni-RV/unirv-monolith`. Este repositório fornece o InovaLab oficial, que assume a operação no endereço `/InovaLab/`. Os apps `apps.inovalab` e `apps.labmaker` do monólito serão aposentados. As regras abaixo orientam o corte e a transferência de dados.

## Identidade compartilhada

A consolidação posterior reúne o negócio em `inovalab_app`, mantendo Accounts separado no sistema independente. O adaptador `INOVALAB_HOST_ADAPTER` define a fronteira com o hospedeiro; referências de identidade continuam por `AUTH_USER_MODEL`. O pacote foi preparado para montagem sob um prefixo e sem dependência dos campos locais do AgroHub. Ver [arquitetura e atualização](modules/24-consolidacao-inovalab.md). A consolidação não incorpora o sistema ao monólito nem resolve a sobreposição com os apps InovaLab/LabMaker existentes lá.

Ao executar dentro do monólito, os módulos devem reutilizar o usuário principal de `apps.accounts.CustomUser`, configurado em `AUTH_USER_MODEL`. As referências de autores, responsáveis, solicitantes e avaliadores devem apontar para esse modelo compartilhado por meio de `settings.AUTH_USER_MODEL` ou `get_user_model()`.

Não criar outro modelo ou tabela de usuário para o InovaLab, nem uma cópia representativa da conta central. O vínculo `agrohub_id` existente no sistema separado pode orientar a associação das identidades durante a transferência de dados. Preservar autoria, responsáveis e históricos ao associar os registros às contas centrais.

## Autenticação e autorização

Reutilizar a autenticação e a sessão compartilhadas do Django no monólito. Para acesso interno e administrativo, seguir as flags e permissões nativas utilizadas pelo projeto de destino, incluindo `is_staff` e `is_superuser`, sem depender do preenchimento manual de `roles`.

`is_staff` é a flag utilizada nas verificações de acesso da equipe no painel LabMaker; `is_superuser` identifica o superusuário do Django. `is_admin` não é uma flag nativa. Os detalhes de quais operações cada condição permite devem seguir as regras do monólito e ser tratados na implementação da migração.

O responsável relata que o campo `roles` retornou vazio e precisou ser preenchido manualmente no Django Admin do monólito para liberar os acessos atuais. Esse relato motiva a orientação futura; não autoriza trocar a fonte de autorização do sistema separado nesta entrega.

## Plano de implementação

1. Em uma branch do monólito, instalar uma revisão fixa de `inovalab-app`. Montar o pacote em `/InovaLab/`, com a sessão de Accounts, foto de perfil, eventos públicos do Ecosystem e contato do monólito. Usar staff ativo para a operação e superusuário ativo para a administração do laboratório. Configurar o processamento local das notificações de e-mail.
2. Trocar a navegação e os acessos no perfil e no Django Admin. Redirecionar URLs antigas somente onde existe destino equivalente; aposentar as demais rotas e a API do LabMaker. Preservar a agenda compartilhada do monólito e os demais portais. Manter as tabelas dos apps legados disponíveis para o inventário, a retenção e o rollback.
3. Inventariar o banco e a mídia do InovaLab atual e os registros dos dois apps antigos no monólito. Para os dados do InovaLab oficial, cruzar as referências de usuário com `agrohub_id` e exigir mapeamento explícito quando não houver correspondência. Preservar IDs, datas, vínculos, históricos e arquivos. Para registros antigos do monólito sem equivalente direto, como orçamentos e publicações, definir o destino com o responsável antes de excluir ou converter qualquer dado.
4. Ensaiar a transferência em bancos e mídias de teste. Conferir permissões, reservas, tarefas, catálogo, estoque, banners, contato, notificações e navegação entre os portais. Para o corte, pausar a escrita e as filas do InovaLab independente, fazer backups verificáveis, transferir o delta final, conferir os registros e ativar o InovaLab no monólito. Manter a revisão anterior e o backup até validar o corte.

A autenticação pela API do AgroHub, a sincronização de papéis e o modelo `accounts.User` continuam em uso na instalação independente durante a transição.

Referências examinadas no monólito: `config/settings/auth.py`, `apps/accounts/models.py`, `apps/common/access.py` e `apps/labmaker/api/permissions.py`.
