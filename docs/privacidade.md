# Privacidade e publicação

Este repositório contém código e documentação demonstrativa; não é um local de
armazenamento de documentos ou dados de pesquisa.

## Regras para o fluxo local

- Execute a leitura de documentos reais somente no ambiente local autorizado.
- Mantenha PDFs reais fora da pasta do projeto. No Windows, use
  `$env:LOCALAPPDATA\pesquisa-dmv-data-pipeline-private\pdfs` como local padrão.
- Não forneça documentos reais a ferramentas externas nem copie conteúdo para issues,
  conversas, logs ou relatórios versionados.
- Mantenha documentos, planilhas, bancos, chaves e saídas fora do repositório.
- Use apenas dados fictícios em testes e exemplos persistidos.
- Substitua evidências por descrições estruturais e marcadores genéricos.
- Não assuma que um arquivo está protegido só porque aparece no `.gitignore`.
- Campos classificados como sensíveis devem permanecer fora da persistência; a suíte
  verifica a configuração dos layouts, mas não substitui uma revisão do fluxo de dados.

## Verificação antes de publicar

1. Revise as alterações e os arquivos rastreados, não apenas os arquivos novos.
2. Confirme que não há documentos, dados identificáveis, saídas locais ou credenciais no
   conteúdo nem nos nomes dos arquivos.
3. Confira que os testes usam apenas conteúdo artificial.
4. Verifique também o histórico: remover um arquivo da versão atual não o apaga de commits
   anteriores.

Se dados sensíveis já foram enviados a um remoto, não publique novas alterações como se a
remoção da árvore atual fosse suficiente. Suspenda a publicação e coordene com os
responsáveis pelo repositório a resposta apropriada, incluindo a avaliação de exposição do
histórico. Nunca faça uma reescrita de histórico compartilhado sem autorização e
coordenação.

Pseudonimização não é anonimização. Não publique chaves de ligação, hashes derivados de
documentos, amostras reais ou contagens e resultados operacionais que possam revelar
informações não destinadas ao portfólio.
