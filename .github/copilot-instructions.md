# Instruções para o GitHub Copilot neste repositório

## Objetivo atual

Protótipo Python para extração de campos de ecocardiogramas em PDFs com camada de texto.
Priorize calibração ECO de um documento por vez. Não avance para ECG ou etapas adiadas
sem orientação do usuário. Não criar gerador de laudos nem PDFs de exemplo persistidos.

## Segurança e integridade dos dados

- Não copie documentos clínicos, valores identificáveis ou dados pessoais para o repositório
  ou para a conversa. Use somente conteúdo fictício nos testes.
- Não leia pastas de dados reais. O diagnóstico de arquivos deve ser executado localmente
  pelo usuário e não deve imprimir o conteúdo do laudo.
- Mantenha PDFs reais fora do repositório. No Windows, use por padrão
  `$env:LOCALAPPDATA\pesquisa-dmv-data-pipeline-private\pdfs`; não sincronize essa pasta
  para serviços externos.
- Nunca infira, estime ou preencha valores clínicos ausentes.
- Cada campo extraído mantém valor bruto, unidade, status (`ok`, `ausente`,
  `nao_encontrado`, `ambiguo`) e origem (arquivo e página).
- `nao_encontrado` significa que o rótulo configurado não foi localizado; não equivale a
  ausência real.
- Não defina faixas de referência clínicas no código. Não implemente interpretação clínica.
- Credenciais não podem ser armazenadas no código.
- Não sugerir login, scraping, automação de navegador, Gmail API ou IMAP.

## Código e validação

- Python com type hints, funções pequenas, docstrings curtas e sem lógica duplicada.
- Parsers devem ter testes para separadores decimais, unidades, campos ausentes e ambíguos,
  PDF sem texto e hash duplicado quando aplicável.
- PDFs de teste são fictícios e temporários; não criar fixtures persistentes em `examples/`.
- Saídas de execução ficam em pastas ignoradas pelo Git.
- Fazer uma tarefa por vez e parar para validação humana antes de avançar para outro ECO.

## Estrutura

`src/ingestion`, `src/extraction`, `src/normalization`, `src/database`, `src/quality`,
`tests/`, `docs/`, `config/` e `scripts/`.
