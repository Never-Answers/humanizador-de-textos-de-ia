# humanizador-de-textos-de-ia

Skill para agentes de LLM voltada à criação e à revisão de textos em português brasileiro. O conjunto reúne diretrizes de redação e um verificador determinístico em Python para cortar vícios lexicais, fórmulas sintáticas repetitivas, marcas de tradução literal do inglês, lusitanismos fora de contexto e resíduos de interface gerados por modelos de linguagem.

A divisão em duas camadas reduz o consumo de tokens e evita edições excessivas. O script `scripts/lint_slop.py` faz a triagem mecânica antes ou depois da escrita e aponta ocorrências objetivas e métricas de estrutura; `SKILL.md` e `references/banned-words.md` orientam o julgamento semântico do agente sobre voz e cadência.

## Estrutura do repositório

```text
.
├── SKILL.md
├── references/
│   └── banned-words.md
├── scripts/
│   └── lint_slop.py
└── tests/
    └── test_lint_slop.py
```

O arquivo `SKILL.md` define o fluxo de criação do zero, o processo de revisão por trechos, as convenções de pontuação do português brasileiro, a calibração de registro e a conferência final silenciosa. Em `references/banned-words.md` fica o catálogo comentado de verbos-muleta, metáforas gastas, clichês narrativos, conectivos burocráticos e padrões de interface proibidos. O verificador `scripts/lint_slop.py` executa a checagem automática apenas com a biblioteca padrão do Python 3.

## Instalação

Copie ou clone o diretório da skill para a pasta reconhecida pelo seu cliente de agente. Em instalações por projeto, use `.agents/skills/humanizador-de-textos-de-ia/`; para disponibilidade global, coloque o diretório na pasta de skills configurada pela ferramenta (por exemplo, `~/.gemini/config/skills/` ou equivalente).

O script auxiliar exige apenas Python 3.10 ou superior e não depende de pacotes externos.

## Modos de registro

A flag `--mode` ajusta os limites de pontuação e os filtros estilísticos do linter ao tipo de texto esperado.

| Registro                           | Flag `--mode` | Comportamento principal                                                                                |
| :--------------------------------- | :------------ | :----------------------------------------------------------------------------------------------------- |
| Padrão ou profissional/corporativo | `geral`       | Configuração padrão; até 1 exclamação a cada 1.000 palavras e checagem completa de jargão corporativo. |
| Mensagens e texto cotidiano        | `cotidiano`   | Sinaliza conectivos solenes, excesso de retomadas burocráticas e presença de sintaxe Markdown crua.    |
| Documentação técnica e didática    | `tecnico`     | Exige zero exclamações, flexibiliza a proporção de listas e libera verbos usuais do domínio técnico.   |
| Textos formais e institucionais    | `formal`      | Exige zero exclamações, libera verbos padrão da escrita institucional e aponta contrações informais.   |
| Ficção, crônica e narrativa        | `criativo`    | Ignora travessões de diálogo, ativa clichês narrativos e mede a densidade de advérbios em `-mente`.    |

## Uso do linter

O script aceita arquivos em disco ou entrada padrão (`-`), com saída em texto compacto (padrão para agentes) ou JSON.

```sh
# Triagem de um arquivo Markdown no modo padrão
python3 scripts/lint_slop.py rascunho.md --mode geral

# Triagem via stdin em modo cotidiano com saída JSON
cat mensagem.txt | python3 scripts/lint_slop.py - --mode cotidiano --format json

# Verificação pós-revisão comparando o resultado com o texto original
python3 scripts/lint_slop.py revisado.md --mode tecnico --compare original.md --strict
```

A saída divide os apontamentos em dois níveis. Itens listados em `ERRORS` indicam falhas objetivas de remoção obrigatória, como vazamentos de interface, placeholders não preenchidos, emojis, lusitanismos inequívocos, aberturas servis de chatbot e paralelismos negativos de molde. Itens em `WARNINGS` funcionam como pistas heurísticas de vocabulário, pontuação, listas, negrito em excesso e uniformidade de frases para avaliação contextual. A cobertura do script é parcial por desenho: termos e fórmulas sem padrão determinístico confiável ficam só em `references/banned-words.md`, para conferência manual do agente.

Quando `--compare <original>` está ativo, o linter confere se URLs (sem considerar parâmetros de rastreamento removidos, como `utm_source`), blocos de código cercados, números salientes e contagem de títulos permaneceram intactos, além de acusar reduções ou expansões acima de 35% na extensão do texto. Por padrão, o comando encerra com código `0` mesmo quando encontra apontamentos, para que ambientes de agente não interpretem o diagnóstico como erro de execução; a flag `--strict` devolve `1` quando há erros objetivos ou regressões graves de integridade, e o código `2` fica reservado para arquivos ausentes.

## Testes

```sh
python3 -m unittest discover -s tests
```

A suíte cobre flexões dos verbos-muleta, fórmulas banidas, emojis, divisão de frases, parsing de Markdown, leitura de arquivo com BOM e as verificações do `--compare`.

## Licença

Este repositório obedece à licença [WTFPL](LICENSE.txt)
