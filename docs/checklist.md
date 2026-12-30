# Checklist de calibração ECO

Use uma cópia local por documento. Não preencha nem versione este checklist com dados,
valores, nomes, datas ou caminhos de documentos reais.

## Antes do diagnóstico

- [ ] O documento foi selecionado e autorizado pelo usuário localmente.
- [ ] O arquivo e qualquer saída estão fora do repositório.
- [ ] A revisão está limitada a um ECO.

## Diagnóstico e revisão

- [ ] O diagnóstico não expôs conteúdo nem valores do documento.
- [ ] Cada pendência foi classificada como `ausente`, `nao_encontrado` ou `ambiguo`.
- [ ] A evidência compartilhada descreve apenas a estrutura, com valores substituídos por
      marcadores fictícios.
- [ ] Nenhum valor foi estimado ou preenchido por plausibilidade.

## Se houver correção

- [ ] A alteração é mínima e preserva as regras dos demais campos.
- [ ] O teste usa fixture fictícia temporária.
- [ ] Separadores decimais, unidades e estados aplicáveis foram verificados.
- [ ] Os testes relevantes passaram.

## Encerramento

- [ ] As pendências e limitações estão explícitas.
- [ ] A validação humana foi concluída antes de avançar.
- [ ] Nenhum arquivo, saída ou resultado real foi adicionado ao Git.
