# Escala compacta do painel

Em 25/10/2026, o responsável solicita que o painel em zoom normal tenha uma
densidade próxima à referência anterior em 80%: fontes e componentes menores,
sidebar mais fina e os quatro indicadores de Controle de Tarefas em uma linha
no notebook.

A entrega foi dividida em três commits: escala geral do painel, navegação
lateral e indicadores de tarefas com conferência responsiva.

## Escala e escopo

Os tokens de `inovalab_app/static/inovalab_app/shared/ui.css` recebem valores
específicos em `.panel-page`, somente a partir de 761 px. Os estilos de layout
continuam em `painel.css` e `modulos.css`. Não se aplica `zoom`, transformação da
página ou alteração do viewport: o zoom e a ampliação do navegador continuam
sob controle do usuário.

| Elemento no desktop | Antes | Depois |
| --- | --- | --- |
| Corpo e navegação | 16 px | 13 px |
| Títulos de página | 28 px | 23 px |
| Títulos de seção | 20 px | 16 px |
| Campos e ações principais, altura mínima | 56 px | 44 px |
| Sidebar | 283 px | 228 px |
| Itens da navegação, altura | 44 px | 36 px |
| Cabeçalho | 74 px | 60 px |
| Margem lateral mínima | 32 px | 26 px |
| Espaço superior/inferior do conteúdo | 64/48 px | 52/38 px |
| Indicadores de tarefas em 1366 px, altura | 140 px | 96 px |

Os espaçamentos, arredondamentos, miniaturas e componentes do dashboard
acompanham a escala menor. Texto auxiliar permanece com pelo menos 10 px.
A navegação permanece expandida no desktop, com os mesmos nomes, destinos,
permissões e logo completa. Até 760 px, continuam os tamanhos anteriores de
leitura e toque, o menu sobreposto e seus controles de foco/Escape.

Login e páginas institucionais conservam sua escala. Modais internos herdam os
tokens do painel e continuam com rolagem, fechamento e alternativas por URL.
Não há alteração nas regras, APIs, modelos ou dados de negócio.

## Indicadores de tarefas

A regra compartilhada quebrava os quatro indicadores em duas colunas abaixo
de 1350 px de **conteúdo**, incluindo notebooks com sidebar visível. O quadro
agora tem regras próprias, sem alterar os contadores das outras listagens:

- Quatro colunas a partir de 700 px disponíveis no conteúdo em desktop.
- Duas colunas entre 451 e 699 px disponíveis em desktop.
- Uma coluna até 450 px disponíveis em desktop; no celular, conserva-se a
  adaptação compartilhada anterior.

Ícones de 48 px, valor de 38 px, padding e gap de 12 px permitem mostrar Demanda,
Criação, Avaliação e Concluídos sem cortar os rótulos. Valores maiores podem
quebrar dentro do cartão. Em 1366 × 768 px, com fixtures idênticas e zoom normal,
o início do quadro passou de aproximadamente 908 para 513 px de altura.

A conferência também encontrou transbordamento no perfil em 320 px com nome
de usuário longo. O cabeçalho da conta permite quebra entre avatar e texto,
preservando seus tamanhos e o formulário.

[Prévia em notebook de 1366 px](screenshots/tarefas-escala-compacta-1366.png).

## Verificação

```powershell
& .\venv\Scripts\python.exe manage.py test --noinput
& .\venv\Scripts\python.exe manage.py check
& .\venv\Scripts\python.exe manage.py makemigrations --check --dry-run
git diff --check
```

Os 666 testes Django passaram; a configuração não apresentou problemas e não
foram detectadas novas migrações.

O Chromium local, via Playwright, conferiu 13 telas em nove larguras: 1920,
1366, 1280, 1024, 900, 768, 760, 390 e 320 px. As 117 combinações responderam
HTTP 200, sem transbordamento horizontal da página ou conteúdo cortado nos
indicadores. Telas: quadro, lista, detalhes e edição de tarefa; dashboard;
agenda, gerenciamento e agendamentos pessoais; materiais, banners,
infraestrutura, usuários e perfil. Dados e sessões vieram de SQLite isolado em
`.private/density-verification.sqlite3`, sem alterar o banco de trabalho.

Também foram conferidos filtros automáticos, limpeza, abas, abertura e
fechamento dos modais de tarefa/agendamento em desktop e celular, ocultação dos
atalhos com modal, menu móvel/Escape/retorno do foco, alternativa sem JavaScript,
preferência de movimento reduzido, acesso de equipe e valores de cinco dígitos.
Não houve erro JavaScript ou HTTP durante esses cenários.

As medidas de fontes e geometria do login e de Início/Sobre/Serviços foram
comparadas com os CSS anteriores em 1366 e 390 px e permaneceram iguais.

Ficam para a depuração do responsável a comparação no notebook real da cliente,
os dados reais extensos e a conferência em Firefox/Safari. Recarregar com
`Ctrl+F5` caso a aba tenha mantido CSS antigo. Entrega local, sem push ou deploy;
aguardar a depuração antes de outra etapa.
