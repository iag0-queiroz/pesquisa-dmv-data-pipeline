# Pipeline local de extração de laudos ECO

Protótipo Python para identificar campos configuráveis em PDFs de ecocardiograma com
camada de texto. O projeto prioriza calibração estrutural de um documento por vez, revisão
humana e proteção de dados. Não interpreta resultados nem preenche valores ausentes.

## Escopo

- Extrair campos a partir de rótulos e layouts configuráveis.
- Preservar valor bruto, unidade, status e origem técnica do campo.
- Distinguir `ok`, `ausente`, `nao_encontrado` e `ambiguo`.
- Diagnosticar um PDF local sem imprimir valores ou texto do documento.
- Verificar mudanças com testes que usam conteúdo fictício e temporário.

O escopo documentado é a calibração ECO, um documento por vez. Outras modalidades,
processamento de lotes e integração com planilhas não fazem parte deste fluxo de portfólio.

## Estrutura

| Diretório | Responsabilidade |
|---|---|
| `src/extraction/` | Extração de campos e associação estrutural |
| `src/normalization/` | Normalização sem inferência de dados ausentes |
| `src/ingestion/` | Leitura local de documentos |
| `src/database/` | Persistência local e utilitários de exportação |
| `src/quality/` | Relatórios técnicos de qualidade |
| `config/` | Layouts e regras configuráveis |
| `scripts/` | Diagnóstico e utilitários locais |
| `tests/` | Testes com fixtures artificiais |
| `docs/` | Fluxo de trabalho, validação e privacidade |

## Configuração e testes

Requer Python 3.10 ou superior.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
```

`reportlab` é usado pelos testes para gerar PDFs fictícios temporários. Não há PDFs de
exemplo persistidos no projeto.

## Diagnóstico local de um ECO

```powershell
python scripts\diagnostico_layout.py "C:\CAMINHO_LOCAL\documento.pdf"
```

Use somente um arquivo autorizado e mantenha-o fora do repositório. No Windows, o local
recomendado é
`$env:LOCALAPPDATA\pesquisa-dmv-data-pipeline-private\pdfs`. O diagnóstico informa tipo,
páginas com texto, campos, status e posição aproximada; valores são mascarados. Ele não
grava saída por padrão. Para qualquer ajuste, use evidência estrutural redigida e valide a
mudança com testes fictícios.

`nao_encontrado` significa que o rótulo configurado não foi localizado. Não significa que
o campo esteja ausente no documento. A conferência final é humana.

## Limitações

- PDFs sem camada de texto não são processados; OCR não está implementado.
- Associações de rótulos são estruturais e podem ser ambíguas.
- Não há interpretação clínica nem faixas de referência.
- O diagnóstico não substitui a validação humana do documento.

## Privacidade

Nunca adicione ao Git PDFs reais, planilhas, bancos locais, dados identificáveis, saídas de
execução ou conteúdo de documentos. Use somente dados fictícios em testes e exemplos.
Consulte [docs/privacidade.md](docs/privacidade.md) antes de preparar uma publicação e
[docs/plano-execucao.md](docs/plano-execucao.md) para o fluxo seguro de calibração.
