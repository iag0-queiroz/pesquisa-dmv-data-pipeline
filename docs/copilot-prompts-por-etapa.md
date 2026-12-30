# Prompts para calibração ECO

Use um prompt por vez e trabalhe somente no documento ECO indicado pelo usuário. Siga
`.github/copilot-instructions.md` e pare para validação humana antes de avançar.

## Diagnóstico estrutural

> Revise somente a estrutura do ECO que indiquei. Não abra outros documentos nem imprima
> texto, valores, identificadores ou caminhos privados. Diferencie `ausente`,
> `nao_encontrado` e `ambiguo`. Relate apenas rótulos genéricos, status e posição
> aproximada; substitua qualquer exemplo por marcadores fictícios.

## Correção mínima

> Com base somente na evidência estrutural redigida que forneci, proponha e aplique a menor
> correção necessária ao ECO atual. Não infira valores ausentes nem relaxe regras de outros
> campos. Cubra a alteração com testes fictícios temporários e execute os testes relevantes.

## Encerramento

> Resuma a mudança sem reproduzir conteúdo do documento. Informe testes, limitações e
> pendências. Pare e aguarde validação humana; não avance para outro ECO, modalidade ou
> lote.
