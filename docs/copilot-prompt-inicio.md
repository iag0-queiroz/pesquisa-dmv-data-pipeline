# Prompt de início para o GitHub Copilot

Este repositório agora prioriza a extração de ecocardiogramas (ECO), um PDF por vez.
Não criar gerador de laudos nem avançar para ECG ou etapas adiadas sem minha orientação.

Siga `.github/copilot-instructions.md` e `docs/plano-execucao.md`. Primeiro examine o
working tree e o código pertinente sem restaurar alterações existentes. Diagnostique
somente o arquivo ECO que eu indicar, sem imprimir ou registrar conteúdo clínico. Explique
o que os status de extração demonstram e o que ainda exige conferência humana. Antes de
alterar o extrator ou o layout, confirme que a evidência distingue falha de extração de
campo realmente vazio. Teste qualquer correção apenas com fixtures fictícias temporárias
e pare para validação humana antes de seguir para outro documento.
