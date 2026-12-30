# Fluxo de calibração ECO

Este documento descreve o fluxo técnico do protótipo sem registrar resultados de
documentos reais. A calibração é feita em um ECO por vez e depende de validação humana
antes de qualquer avanço.

## Princípios

- Usar somente documentos autorizados, processados localmente.
- Manter PDFs reais fora do repositório; no Windows, o local padrão é
  `$env:LOCALAPPDATA\pesquisa-dmv-data-pipeline-private\pdfs`.
- Não copiar texto, valores, identificadores, nomes ou caminhos privados para o repositório
  ou para a conversa.
- Não estimar nem completar valores clínicos ausentes.
- Preservar valor bruto, unidade, status e origem (arquivo e página) nos resultados locais.
- Usar somente fixtures fictícias e temporárias nos testes.
- Não implementar OCR, interpretação clínica ou faixas de referência neste fluxo.

## Etapas

1. **Selecionar um documento:** o usuário escolhe localmente o ECO autorizado a revisar.
2. **Diagnosticar a estrutura:** executar o diagnóstico mascarado e observar apenas rótulos,
   status e posições aproximadas.
3. **Classificar cada pendência:** diferenciar rótulo não localizado, valor vazio e
   associação ambígua. Nenhum desses estados autoriza inferência.
4. **Descrever a evidência:** registrar somente estrutura redigida, como seção, rótulo
   genérico, quebra de linha ou posição. Substituir valores por marcadores fictícios.
5. **Fazer uma correção mínima:** alterar apenas a regra necessária, mantendo as proteções
   dos demais campos.
6. **Testar a correção:** usar fixture fictícia temporária e cobrir o caso corrigido e os
   estados relacionados.
7. **Parar para revisão humana:** apresentar o comportamento técnico e aguardar validação
   antes de iniciar outro documento.

## Estados de extração

| Status | Significado |
|---|---|
| `ok` | Um valor foi localizado conforme a regra configurada |
| `ausente` | O rótulo foi localizado, mas não há valor utilizável associado |
| `nao_encontrado` | O rótulo configurado não foi localizado |
| `ambiguo` | A associação entre rótulo e valor não é segura |

`nao_encontrado` não equivale a ausência real no documento. Todos os estados podem exigir
conferência visual local.

## Critério de conclusão

A calibração de um documento termina quando a estrutura e os estados relevantes foram
conferidos, os testes fictícios passam e as pendências estão explícitas. Não avançar para
outro documento ou modalidade sem orientação e validação humana.
