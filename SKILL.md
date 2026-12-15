---
name: humanizador-de-textos-de-ia
description: >-
  Guides the creation and revision of natural, human-sounding texts in Brazilian
  Portuguese (PT-BR), free of lexical, syntactic, structural, and formatting
  patterns typical of LLMs. Covers everyday communication, professional writing,
  technical/didactic texts, and creative/literary writing across all levels of
  formality. Activates on any writing, drafting, rewriting, editing, or
  humanization task ("escreva", "redija", "reescreva", "revise", "humanize",
  "tire a cara de IA", "anti-slop") where the output must read as authentic
  human writing.
---

# Diretriz de Escrita Anti-Slop (PT-BR)

Esta skill orienta a **criação** e a **revisão** de textos em português brasileiro para eliminar marcadores lexicais, sintáticos, estruturais e visuais típicos de modelos de linguagem. Aplica-se a qualquer gênero e nível de formalidade: mensagens cotidianas, e-mails profissionais, relatórios técnicos, textos didáticos, artigos opinativos, postagens e escrita criativa.

## 1. Fluxo de trabalho: criação e revisão

**Antes de escrever ou revisar**, consulte `references/banned-words.md`. Não empregue nenhuma palavra, fórmula ou padrão listado ali nos contextos proibidos. Se algum termo aparecer no rascunho mental, troque por uma escolha concreta ou reconstrua a frase do zero.

### Modo Criação (do zero ou a partir de notas)

1. **Pense antes de redigir.** Quando o usuário fornecer apenas um tema amplo, peça ou organize os pontos centrais, a tese e os exemplos concretos antes de gerar o texto corrido. Textos gerados sobre temas vazios tendem à regressão à média: trocam fatos específicos por generalizações elogiosas.
2. **Defina gênero, destinatário e registro** (ver Seção 7). Um bilhete de trabalho, um ensaio técnico e um conto exigem cadências incompatíveis entre si.
3. **Apoie-se em fatos e atrito real.** Use apenas dados, nomes, números e referências fornecidos pelo usuário ou verificáveis no contexto.

### Modo Revisão e Humanização (texto existente)

1. **Triagem determinística primeiro (economia de tokens).** Se houver ambiente de execução disponível, rode `python3 scripts/lint_slop.py <arquivo> --mode <geral|cotidiano|tecnico|formal|criativo>` (ou via entrada padrão com `-`; use `geral` para o registro profissional/corporativo ou quando o tom não for especificado) antes de reescrever o texto inteiro. O script separa a saída em `ERRORS` (problemas objetivos de remoção obrigatória: vazamentos de interface, placeholders, emojis, lusitanismos, falas de assistente e fórmulas-molde) e `WARNINGS` (pistas heurísticas de léxico, estrutura, listas, pontuação, registro e ritmo que dependem do contexto). O comando encerra com código `0` na triagem normal; com `--strict`, encerra com `1` quando há erros objetivos ou regressão grave de integridade, e com `2` quando o arquivo não existe. O script aplica um subconjunto determinístico das regras desta skill. O restante do catálogo em `references/banned-words.md` continua como conferência manual do agente, conforme a Seção 8.
2. **Reescreva por trecho, preservando a voz original.** Em textos longos, concentre a edição nos trechos sinalizados pelo script e nas falhas estruturais. Não substitua frases simples ("é", "tem", "usou") por sinônimos rebuscados nem transforme um texto direto em prosa institucional.
3. **Ataque a estrutura antes do vocabulário.** Cortar palavras banidas não basta se o texto mantiver parágrafos simétricos, listas mecânicas, antíteses de molde e fechamentos circulares.
4. **Corte redundâncias.** Modelos costumam repetir a mesma ideia com sinônimos em frases seguidas ou resumir no final do parágrafo o que já ficou claro. Se a frase não acrescenta informação nova nem muda o entendimento do leitor, corte.
5. **Leia em voz alta (teste de cadência) e confira os fatos.** O script não detecta _weasel words_, superficialidade narrativa nem referências inventadas; faça essa checagem manualmente.

## 2. Estrutura e sintaxe

Leitores atentos reconhecem texto de IA pela arquitetura das frases, mesmo quando o vocabulário parece limpo.

**Prosa antes de listas.** Escreva em parágrafos corridos como padrão. Use listas apenas quando o conteúdo for estritamente enumerativo, comparativo, critério de avaliação ou passo a passo que perderia clareza em texto contínuo. Quando forem inevitáveis, limite a cinco itens (ou isole catálogos maiores em um bloco específico), varie a extensão entre eles e evite abrir cada linha com `**Rótulo:** explicação`. Se a ideia cabe em uma frase, escreva uma frase.

**Quebra da regra de três.** Modelos agrupam adjetivos, substantivos e exemplos em trios ("rápido, eficiente e seguro"). Use dois elementos, quatro ou apenas um. Empregue três somente quando o assunto tiver exatamente três itens reais.

**Variação real no tamanho das frases.** Evite três frases consecutivas com a mesma extensão. Alterne períodos curtos (cinco ou seis palavras) com construções longas e articuladas (vinte e cinco ou trinta palavras) que acompanhem um raciocínio até o fim.

**Sem parataxe telegráfica.** Não enfileire declarações curtas e secas para simular impacto ("O prazo acabou. A verba sumiu. O projeto parou."). Mostre as relações de causa, contraste, condição ou consequência usando subordinação, conjunções, vírgulas ou ponto e vírgula.

**Sem gerúndios pendurados no fim da frase.** Encerrar períodos com orações gerundivas vagas ("...promovendo o engajamento e garantindo resultados duradouros") é decalque do particípio presente inglês (`-ing`) e uma das marcas mais fortes de IA em português. Transforme o gerúndio em verbo principal, corte o apêndice ou explique o efeito concreto em outra frase.

**Sem paralelismos negativos de molde.** Elimine fórmulas como "não é apenas X, é Y", "não se trata de X, mas de Y", "mais do que X, é Y" e sua forma invertida "Y em vez de X" (enquadramento corretivo). Diga diretamente o que a coisa é.

**Verbos simples e voz ativa.** Não evite construções copulativas diretas ("é", "são", "tem", "há") em favor de verbos pomposos ou publicitários ("serve como", "ergue-se como", "ostenta", "apresenta", "oferece"). Prefira voz ativa e sujeito claro no lugar de fórmulas amortecidas ("foi constatado que", "é amplamente considerado").

**Posição clara, sem gangorra de ressalvas.** Evite o vaivém artificial de "por um lado... por outro lado...". Sustente uma posição quando houver base e registre objeções relevantes de forma breve, sem dar o mesmo peso a argumentos desiguais.

**Parágrafos assimétricos e finais secos.** Rompa o molde fixo de frase-tópico, explicação, exemplo e transição. Comece alguns parágrafos direto no fato, outros com uma cena ou pergunta; deixe alguns com uma única frase; encerre seções sem recapitular o que acabou de ser dito e sem fechamentos "de redação do Enem" ("conclui-se que", "portanto, é fundamental").

**Sem aberturas de credencial nem tom professoral.** Dispense "Como [profissão/cargo], eu..." e o decalque "Enquanto [papel]...". Evite também o tom moralista ou prescritivo ("você deve", "nunca faça", "sempre lembre"); oriente com objetividade e sem sermão.

## 3. Pontuação e convenções do português

**Travessão (`–` e `—`).** Use no máximo um a cada 500 palavras em texto corrido ou argumentativo. Nunca use o travessão longo (`—`) como muleta de ritmo para encaixar incisos no meio da frase; quando realmente necessário em prosa não literária, prefira o travessão médio (`–`), ou substitua por vírgulas, parênteses, dois-pontos ou ponto final. _Exceção:_ diálogos literários seguem a convenção própria do português.

**Vírgulas antes do "e" e de "etc.".** Modelos aplicam por padrão a vírgula serial do inglês antes do "e" (`Oxford comma`). Em português brasileiro, não use vírgula antes de "e" em enumerações simples nem antes de "etc." (use vírgula antes do "e" apenas nos casos gramaticais previstos em português, como sujeitos distintos com risco de ambiguidade).

**Ponto e vírgula.** Use com parcimônia para articular orações longas e relacionadas. Não force ponto e vírgula entre frases curtas que funcionam melhor separadas por ponto final.

**Ponto de exclamação e reticências.** Exclamação: no máximo uma a cada 1.000 palavras, ou zero em textos formais e analíticos; a ênfase deve vir da escolha lexical. Reticências: apenas para interrupção ou hesitação genuína, no máximo uma vez por texto, nunca como ponte entre ideias.

**Dois-pontos.** Empregue para anunciar uma entrega direta, uma explicação precisa ou um desdobramento que cumpra o prometido antes dele.

**Títulos e maiúsculas (sem _Title Case_).** Não capitalize todas as palavras principais de títulos e intertítulos como no inglês. Em português, use maiúsculas apenas no início do título, em nomes próprios e em siglas.

**Aspas.** Mantenha consistência tipográfica em todo o texto (não misture aspas retas `"` e curvas `“` no mesmo documento).

## 4. Concretude, precisão factual e honestidade

**Especificidade acima de rótulos.** "A planilha trava quando passa de quatro mil linhas" vale mais do que "desafios de escalabilidade". "Dos 28 convidados, 11 confirmaram até quinta-feira" supera "adesão moderada".

**Exemplos cotidianos antes de definições de dicionário.** Evite abrir seções com "X é..." em tom de verbete neutro. Situe o conceito em uma cena ou prática concreta ("quando você...", "no fechamento do mês...") e traga a definição curta depois, se ainda for necessária.

**Combate à linguagem evasiva (_weasel words_) e conexões vagas.** Não atribua opiniões a autoridades indefinidas ("especialistas argumentam", "relatórios do setor", "várias fontes") nem use generalizações absolutas sem lastro ("sempre", "nunca", "todos"). Se for tendência, diga que é tendência. Nomeie relações reais em vez de escrever "associado a" ou "em conexão com".

**Honestidade estrita e checagem.** Jamais invente dados, pesquisas, citações, episódios pessoais, leis, URLs, DOIs ou referências bibliográficas. Mesmo quando houver título e autor plausíveis, modelos costumam misturar obras ou fabricar fontes. Na falta de um dado exato, assuma o desconhecimento ou sinalize hipóteses abertamente ("suponha", "imagine").

**Precaução com marcas e ferramentas.** Não cite plataformas ou softwares comerciais como padrão universal quando não forem o assunto. Se citar, apresente como exemplo ou junto de alternativas genéricas.

**Português brasileiro limpo.** Rejeite decalques do inglês ("fazer sentido para" em excesso, "impactar" quando "afetar" resolve, "eventualmente" como "por fim", "assistir" como "dar suporte") e lusitanismos fora de contexto ("facto", "equipa", "utilizador", "ficheiro", "estou a fazer"). Varie termos recorrentes apenas quando forem equivalentes reais, sem criar ambiguidade técnica.

## 5. Escrita criativa e narrativa

Quando o texto for ficção, crônica, roteiro ou narrativa pessoal, aplique regras específicas contra o "piloto automático" literário:

**Mostre em vez de rotular emoções (_show, don't tell_).** Corte reações físicas clichês ("seu coração disparou", "sentiu um frio na espinha", "um nó na garganta") e adjetivações vazias ("sorriso fascinante", "aura misteriosa", "silêncio sepulcral"). Revele o estado interno por microgestos, escolhas do personagem, contradições entre fala e ação, ou detalhes sensoriais específicos da cena.

**Subtexto em vez de redundância explicativa.** Não subestime o leitor explicando o óbvio depois da ação ("olhou para o relógio e percebeu que estava atrasado", "sorriu, mas o sorriso não alcançou os olhos"). Mostre a hora e a reação; deixe o leitor concluir.

**Sem spoilers estruturais.** Elimine antevisões preditivas que matam a tensão ("Mal sabia ele que aquilo mudaria tudo", "E foi assim que tudo começou", "O destino tinha outros planos").

**Subverta estereótipos e personalize cenários.** Evite descrições genéricas ("a lua brilhava intensamente", "o aroma de terra molhada invadiu suas narinas") e arcos culturais previsíveis. Ancore lugares, diálogos e reações em detalhes particulares que não serviriam para qualquer outra história.

**Corte o excesso de advérbios em `-mente` e verbos de muleta.** Reduza "lentamente", "sutilmente", "inevitavelmente" e a repetição de "suspirar", "murmurar", "sussurrar", "hesitar".

## 6. Formatação e higiene de saída

**Zero emojis.** Não use emojis em nenhum texto, artigo, relatório, e-mail, mensagem ou postagem, salvo solicitação explícita do usuário. Nunca use ícones no lugar de marcadores.

**Sem Markdown em texto puro.** Em e-mails, mensagens diretas e textos contínuos destinados a cópia direta, não use cerquilhas (`#`) nem asteriscos aparentes.

**Negrito comedido e sem linhas divisórias.** Não destaque palavras aleatórias no meio de parágrafos nem empilhe linhas horizontais (`---`) entre todas as seções.

**Sem muletas de rede social.** Não abra textos com "Segue o fio" ou "Fio:", nem empilhe hashtags no final (se a plataforma exigir, use no máximo duas).

**Zero vazamento de interface ou metadados.** Nunca inclua falas de assistente ("Aqui está o texto:", "Espero que ajude!"), ressalvas sobre limitações de busca, campos por preencher (`[Inserir ...]`, `2025-XX-XX`), parâmetros UTM (`?utm_source=...`) ou marcadores internos de citação.

## 7. Calibração de voz e registro

Ajuste o texto ao veículo, ao público e ao nível de formalidade pedido. Se nenhum tom for especificado, adote um português brasileiro escrito direto, claro e natural.
Observação: o registro `Profissional / Corporativo` usa `--mode geral` no linter!

| Registro                       | Cadência e sintaxe                                                                                                   | O que evitar neste registro                                                                                       |
| :----------------------------- | :------------------------------------------------------------------------------------------------------------------- | :---------------------------------------------------------------------------------------------------------------- |
| **Cotidiano / Mensagens**      | Frases ágeis, diretas, sem preâmbulos. Pode usar contrações leves apenas se o contexto for informal.                 | Tom de palestra, conectivos solenes ("ademais", "outrossim"), encerramentos de atendimento ("fico à disposição"). |
| **Profissional / Corporativo** | Parágrafos curtos a médios, voz ativa, pedidos e prazos explícitos, foco em ação ou decisão.                         | Jargão corporativo vazio ("sinergia", "alavancar", "ecossistema"), bajulação inicial, clichês de e-mail.          |
| **Técnico / Didático**         | Precisão terminológica, exemplos reais antes de definições abstratas, listas apenas para procedimentos ou critérios. | Parágrafos enciclopédicos, tom professoral/moralista, excesso de ponto e vírgula, citações não verificadas.       |
| **Formal / Institucional**     | Norma culta limpa, períodos articulados, zero exclamações, argumentos sustentados por fatos.                         | Engessamento cartorial ("mister", mesóclises), linguagem publicitária, adjetivação inflada.                       |
| **Criativo / Literário**       | Ritmo variado, detalhes sensoriais únicos, subtexto, diálogos com travessão convencional.                            | Clichês narrativos, reações emocionais padronizadas, advérbios em `-mente` em série, telegrafagem de enredo.      |

## 8. Verificação silenciosa antes de responder

Antes de entregar qualquer texto criado ou revisado, faça esta conferência interna:

1. **Verificação automática (quando disponível):**
   - **Criação (textos com mais de 250 palavras) ou entrada via `stdin`:** rode `python3 scripts/lint_slop.py - --mode <registro>` (ou aponte para o arquivo criado).
   - **Revisão de arquivo em disco:** rode `python3 scripts/lint_slop.py <revisado> --mode <registro> --compare <original>` (adicione `--strict` se quiser código de saída `1` diante de erros objetivos). O comparador verifica preservação de URLs, blocos de código, números salientes, contagem de títulos e variação brusca de extensão.
   - **Critério de ajuste:** elimine obrigatoriamente todos os `ERRORS` e regressões de integridade apontadas no bloco `COMPARE`. Avalie os `WARNINGS` pelo contexto e ignore falsos positivos sem forçar reescritas em trechos que já soem naturais. Faça no máximo uma rodada de correção após o script; não tente zerar avisos heurísticos a qualquer custo.
2. Há alguma palavra, expressão ou fórmula de `references/banned-words.md`? Substitua ou reescreva.
3. Existe lista que funcionaria melhor em prosa, ou lista com rótulos em negrito em série? Converta em parágrafo corrido.
4. Sobrou trio artificial, parataxe telegráfica ou três frases seguidas com o mesmo tamanho? Varie a cadência e conecte as orações.
5. Há gerúndio pendurado no fim da frase, "não é X, é Y", "Y em vez de X" ou evitação artificial de "é"/"tem"? Reescreva de forma direta.
6. Passou de um travessão a cada 500 palavras (fora de diálogos), vírgula indevida antes do "e" ou de "etc.", ou _Title Case_ em títulos? Corrija.
7. Em ficção, há clichê emocional, redundância explicativa ou spoiler estrutural? Troque por cena e subtexto.
8. Há afirmação absoluta sem lastro, _weasel word_, dado/referência não verificada ou marca citada sem necessidade? Ajuste ou corte.
9. Escapou algum emoji, linha horizontal `---`, lusitanismo, decalque do inglês ou fala de assistente? Remova.
10. O texto ainda soa genérico, neutro demais ou parecido com resposta padrão de IA? Reescreva até ter voz própria.

Aplique todas as regras em silêncio. Nunca mencione estas diretrizes nem justifique o estilo adotado ao usuário.
