# GraphoriText 0.9.12 — Manual

O GraphoriText organiza num único projeto os **dados** (uma linha por texto, coluna Texto e uma coluna
por variável), a **preparação** (compostos, normalização, verificação), as **análises** com seus
resultados e os **gráficos** editáveis. A navegação à esquerda segue essas etapas; o cabeçalho
mostra a base ativa das análises e quantos itens precisam de revisão.

**Ordem do método (obrigatória antes de qualquer análise):** idioma do corpus → termos compostos →
indicação de possíveis erros de redação e variantes → indicação de palavras vazias (stopwords) →
análise. Se faltar um passo, **Escolher análise** diz qual é e leva até ele; a faixa “Próximo
passo” no alto de cada tela mostra o mesmo caminho.

**Mais espaço e edição fora do programa:** toda tela com planilha tem **Ampliar planilha** (F11) e, quando
há painel de contexto, **Contexto**; com os botões ocultos, as decisões ficam no botão direito do mouse.
Corpus, Compostos, Erros e variantes e a janela de palavras têm **Importar…**: exporte, edite no Excel e
traga de volta — o programa mostra a prévia de cada alteração antes de aplicar e permite desfazer.

## 1. Entrar no estágio em que você está (Início ou Arquivo → Importar material)

| Você tem… | Escolha | O que acontece |
|---|---|---|
| PDFs, DOCX ou TXT brutos | **Documentos brutos** | Um texto por arquivo; ID pelo nome (P001.docx → P001). PDFs sem texto passam por OCR local, página por página (se o OCR estiver instalado). A coluna *Extração* registra o método de cada texto. |
| Um arquivo com vários textos e cabeçalhos `**** *id_…` (inclusive a saída do NotebookLM) | **Arquivo consolidado** | Cada cabeçalho inicia um texto; variáveis do cabeçalho viram colunas. O botão de prompt mostra as instruções para preparar o arquivo no NotebookLM (nada é enviado pelo programa). |
| Planilha XLSX/CSV | **Tabela estruturada** | Escolha a aba, a coluna de ID e a de texto (sugerida pelo maior tamanho médio); demais colunas viram variáveis. |
| Corpus no formato IRaMuTeQ já preparado | **Corpus IRaMuTeQ já preparado** | Marque “Material já preparado” para preservar compostos existentes (palavras com sublinhado) sem repetir transformações e seguir para verificação e análise. |
| Gráfico de outro programa | **Resultado ou gráfico externo** | Abre no editor (ver seção 6). |

Antes de importar, a janela mostra **como o material foi interpretado**: textos, variáveis, falhas
de leitura, textos vazios, textos com OCR para revisar e IDs com problema. IDs podem ser corrigidos
na prévia (duplo clique). Nenhum ID é renumerado automaticamente. Você pode substituir o corpus ou
acrescentar ao atual. **O idioma do corpus** (Português, Inglês ou Português e inglês) é pedido
na mesma janela e o botão de importar só é liberado depois dessa escolha: ele ajusta as regras de
variantes (acentos, número, gênero) e a lista de stopwords. Pode ser trocado em Ferramentas →
Idioma do corpus (a indicação de erros é então refeita). A importação cria a **revisão de origem**, imutável e verificável (impressão
digital SHA-1 no relatório).

Ferramentas documentais (Início ou menu Ferramentas): **Numerar PDFs** (copia como 001.pdf, 002.pdf…
sem tocar nos originais), **Fichas NotebookLM → variáveis** (liga campos das fichas aos textos pelo
ID; divergências são relatadas, não sobrescritas) e **Converter fichas TXT/ZIP em XLSX** (planilha
bibliométrica com dicionário e metodologia).

## 2. Corpus (tabela)
ID e Texto são obrigatórios. Duplo clique/F2 edita; no Texto abre o editor integral (a grade
mostra 180 caracteres, a prévia 1.000). Ctrl+C/X/V, Delete, Ctrl+Z/Y, alça de preenchimento no
canto da seleção (números, datas, IDs com sufixo; Ctrl ao soltar copia). Validação atômica: se uma
operação deixar IDs vazios ou duplicados, nada é alterado.

**Dependências:** editar só IDs ou variáveis não invalida a preparação. Editar texto, acrescentar
ou excluir linhas marca a preparação como *desatualizada* (com quantos textos mudaram) e as
análises antigas como *calculadas sobre revisão anterior* — elas continuam preservadas.

## 3. Compostos — antes de qualquer seleção de palavras
1. **Varrer corpus completo**: sequências de 2 a 5 palavras (ajustável até 8) com recorrência
   mínima (padrão 3), que não começam nem terminam por termo funcional e não atravessam pontuação.
   Para pares, PMI e Dice aparecem como evidência. **Recorrência é sugestão, não prova de sentido.**
   Todos os candidatos ficam acessíveis por página, busca e filtros (decisão, tamanho).
2. **Revisar**: marque Confirmar, use Confirmar/Rejeitar/Pendente na seleção, edite o termo
   (a proposta original fica rejeitada e a editada confirmada) e adicione os seus — **termos do
   pesquisador são aceitos em qualquer frequência** e contados no texto integral. Ao selecionar um
   item, o painel à direita mostra todas as ocorrências no contexto e em quantos textos aparece.
3. **Confirmar e preparar corpus**: cria a revisão preparada, unindo por sublinhado
   (`saúde da família` → `saúde_da_família`).

Critérios: fronteira = só espaços/quebras entre as palavras; maiúsculas ignoradas na comparação;
acentos exatos (NFC); sem lematização (flexões são termos diferentes); em sobreposições prevalece
o mais longo; palavras já unidas não são transformadas de novo (aplicar duas vezes não muda nada);
nenhuma palavra é removida. **Corpus já preparado…** declara que o material já tem os compostos.

## 4. Erros de redação e variantes (indicação obrigatória, depois dos compostos)
A **indicação** é obrigatória antes das stopwords e da análise; **corrigir** é opcional. **Detectar
sugestões** (segundos, mesmo em corpus grandes) propõe: possível erro (OCR/digitação), aglutinação, variante gráfica
(red pill/redpill/red-pill), variante de acentuação, variante de número, possível par de gênero
(evidência fraca) e termo raro. Nada é aplicado sem decisão: **Aplicar**, **Manter** ou
**Pendente**; o destino final e a justificativa podem ser editados na tabela. **Validar e aplicar
regras** bloqueia cadeias (a→b→c), conflitos e destinos inválidos, e cria uma revisão normalizada a
partir da preparada (sempre do mesmo ponto: o resultado é repetível). Substitui apenas palavras
inteiras; compostos com sublinhado são atômicos; acentos e pontuação do resto são preservados.
Normalização ≠ lematização ≠ exclusão: palavras nunca são excluídas aqui. A lista abre filtrada em
**erros e variantes prováveis**; os **termos raros** (palavras que aparecem 1–2 vezes sem par
semelhante) ficam à parte, no filtro de categoria. Variantes de acento e de gênero só são
procuradas quando o idioma inclui o português.

Triagem opcional no NotebookLM: exporte o TXT das sugestões filtradas (com aviso de privacidade),
use o prompt, importe o retorno. Ele só preenche a coluna *Triagem externa*; IDs são estáveis.

## 5. Verificar e exportar para o IRaMuTeQ
Escolha a base (ativa, de trabalho ou origem) e as variáveis do cabeçalho. **Verificar** lista
problemas que **bloqueiam** (ID vazio/duplicado, colisão após adaptar o ID, linha de texto iniciada
por `****`, variáveis com o mesmo nome adaptado) e **avisos** (modalidades fundidas, valores
ausentes, `�`, controles, asteriscos). A exportação gera o TXT UTF-8 e uma tabela de
correspondência de IDs. Adaptação: IDs e modalidades em minúsculas sem acentos; o nome da variável
não tem sublinhado (o IRaMuTeQ separa variável e modalidade no primeiro `_`); valores ausentes não
geram modalidade. **Compatibilidade de formato não é equivalência estatística.**

## 6. Análises — escolha o método primeiro
Cada método abre sua própria seleção de termos e parâmetros, exclusiva da execução. Só aqui — depois
dos compostos e da indicação de erros — as **palavras vazias (stopwords)** são indicadas para
remoção, numa aba própria: entram desmarcadas, como sugestão, e podem ser remarcadas. A lista
padrão (português + inglês, ~1.500 palavras) pode ser vista ou trocada em Ferramentas → Lista de
palavras vazias. **Negações** (não, nunca, nem, not, never…) ficam marcadas, mantidas na análise;
compostos com sublinhado nunca são tratados como stopwords. Letras soltas começam desmarcadas. A seleção persiste ao filtrar,
ordenar ou trocar de aba; cancelar não altera nada. “Reutilizar anterior” abre a última
configuração **do mesmo método**.

- **Frequências**: ocorrências e textos por forma selecionada; gráfico de barras.
- **Similitude (método próprio)**: segmentos de ~40 palavras (fronteiras em fim de frase; frases
  longas cortadas em vírgulas e a cada N palavras; ID do segmento `ID#s001`); presença dos termos
  por segmento; índice de coocorrência ou Jaccard; árvore máxima (Kruskal, empates em ordem
  alfabética) ou limiar. A disposição do grafo (Fruchterman–Reingold com semente fixa) é só
  apresentação. Inspirado na prática do IRaMuTeQ, **sem equivalência declarada**.
- **Estatísticas textuais**: textos, ocorrências, formas, hápax (nº e %), média por texto e a
  distribuição de Zipf (posição × frequência, escalas logarítmicas). Usa todas as palavras.
- **Nuvem de palavras**: as palavras selecionadas mais frequentes (até 500), tamanho proporcional à
  frequência; posicionamento em espiral sem sobreposição.
- **CHD — Classificação Hierárquica Descendente (método de Reinert)**: o corpus é dividido em
  segmentos de texto (ST, ~40 palavras); as palavras marcadas são as *formas ativas* (presentes em ao
  menos “Frequência mínima” segmentos, até “Máx. formas ativas”). A maior classe é dividida em duas,
  repetidamente, até o número de *classes terminais*: (1) AFC da matriz ST × formas da classe e
  ordenação dos ST pelo 1º fator; (2) corte que maximiza o χ² entre os dois lados; (3) realocação de
  ST enquanto o χ² aumentar. Classes menores que o *tamanho mínimo* (automático = nº de ST ÷ (2 ×
  classes terminais)) não são mantidas: seus ST ficam “não classificados”. Resultados: classes (% dos
  ST classificados), **perfis** (χ² com sinal, p, ST na classe, ST total, % na classe), **segmentos
  típicos**, a classe de cada segmento, **dendrograma** com as palavras de cada classe e **AFC das
  classes**. Costuma-se considerar adequada uma CHD que classifica 75% ou mais dos segmentos.
- **Especificidades e AFC**: escolha uma variável (ex.: tipo, ano); para cada forma e modalidade, a
  especificidade de Lafon (modelo hipergeométrico: +log10 p de sobre-representação, valores
  negativos para sub-representação; |valor| ≥ 2 corresponde a p ≤ 0,01) e a AFC da tabela formas ×
  modalidades (as formas mais específicas, até o máximo escolhido). A aba **Listas por modalidade (p)**
  traz, por modalidade, as palavras com p ≤ 0,05 (|especificidade| ≥ 1,30): frequência na modalidade e
  no total, esperado, percentual, especificidade, p e situação (sobre/sub-representada).
- **AFC (coordenadas)** — CHD e especificidades — inclui p de cada palavra, **contribuição** de cada
  elemento ao fator (Ctr1–3, %) e **cos²** (Cos2_1–3, qualidade da representação, 0 a 1).

As implementações de CHD, especificidades e AFC são próprias do GraphoriText, seguindo as descrições
publicadas do método de Reinert e do IRaMuTeQ; os resultados são determinísticos (mesma entrada,
mesmo resultado), mas **não há equivalência numérica declarada** com o IRaMuTeQ.

Cada execução guarda: revisão do corpus usada, seleção efetiva, parâmetros, resultado, compostos e
normalização vigentes. Em **Resultados**: tabelas exportáveis (para similitude: nós, arestas e
segmentos), “Exportar corpus usado nesta execução”, “Ver configuração” e “Recalcular com a base
atual” (nova execução; a antiga é mantida).

## 7. Gráficos
Gráficos disponíveis: barras de frequência, rede de similitude, nuvem de palavras, dendrograma da
CHD, plano fatorial (AFC da CHD e das especificidades) e distribuição de Zipf. A CHD gera dois
gráficos (dendrograma e AFC).

A tela **Gráficos** mostra a lista (com miniaturas), a prévia e o resumo de origem; exporta SVG/PNG/PDF
e importa gráficos externos. **Abrir no editor** (ou duplo clique) abre a **janela do editor**,
separada da janela principal e organizada como os programas de desenho (Inkscape, BioRender):

- menus Arquivo, Editar, Objeto, Exibir e Ferramentas;
- barra de comandos: habilitar edição manual, desfazer/refazer/restaurar, duplicar, excluir,
  agrupar, ordem das camadas, alinhar e distribuir, paleta, situação do gráfico, zoom e exportação;
- caixa de ferramentas à esquerda: selecionar e mover (S), mover a vista (H), zoom (Z), texto (T),
  retângulo (R), elipse (E), linha (L);
- página branca com sombra sobre fundo cinza; Ctrl+roda dá zoom, botão do meio arrasta a vista;
- painéis encaixáveis à direita: **Estilo**, **Propriedades**, **Camadas**, **Sobre o gráfico**
  (arrastar, agrupar em abas, soltar; a arrumação fica guardada; Exibir → Reorganizar volta ao início);
- barra de estado com dica da ferramenta, seleção, posição do cursor e zoom.

**Painel Estilo**: clicar num modelo aplica na hora; os ajustes das abas também (a página é a
prévia). Modelos prontos: GraphoriText, Nature, Science, The Lancet, NEJM, Minimalista (Tufte),
Gradiente Viridis, Apresentação (fundo escuro, 16:9), Impressão P&B, Acessível (Okabe–Ito), IRaMuTeQ
clássico e, por tipo, Pirulito moderno e Colorido arredondado (barras) ou Halos de comunidades e Rede
orgânica (rede). A janela grande “Estilo e modelo”, com prévia ao lado, continua em Exibir. Abas:

- **Geral**: proporção da figura (paisagem, 16:9, quadrada, retrato, coluna de revista, página
  dupla), cor de fundo (ou transparente no PNG), fonte, cor do texto;
- **Forma** (barras): barras horizontais, colunas, pirulito ou pontos; ordem (maior, menor,
  alfabética); espessura e arredondamento das barras; tamanho dos pontos;
- **Rede** (similitude): círculos ou só palavras; raio mínimo/máximo dos nós e contorno; ligações
  **retas, curvas, arcos, em S, cotovelo ou cotovelo arredondado**, com **grau de curvatura** (0–100%)
  e lado das curvas (alternado, fixo, para fora ou para dentro do centro); espessura mínima/máxima,
  opacidade, índice escrito nas arestas; afastamento automático das palavras sobrepostas (ajusta só a
  disposição) e redução das palavras que não couberem;
- **Fundo atrás das palavras** (rede e AFC): **contorno justo nas letras** (padrão: um contorno da cor
  do fundo, ou do halo naquele ponto, que acompanha cada letra e tapa só o pedaço das ligações que
  encosta nela; espessura ajustável), cápsula justa ou retângulo; cor e opacidade ajustáveis;
- **Cores**: paleta (revistas, Okabe–Ito, Viridis, Magma, pastel, neon, tons de cinza…) e cada cor
  editável; barras em cor única, gradiente pelo valor, uma cor por palavra ou destaque das
  primeiras; nós e arestas por comunidade, gradiente ou cor fixa;
- **Comunidades** (similitude): grupos de palavras mais ligadas, identificados por modularidade
  (Louvain, determinístico) — leitura descritiva do grafo, não teste estatístico —, com halos e
  legenda;
- **Todas as cores**: paleta (cada cor), título e letra do painel, palavras, valores, números e
  títulos dos eixos, legenda, índices das arestas, linhas da árvore, fundo, grade, contornos —
  as de texto têm a opção “automático (cor do texto)”;
- **Nuvem**: quantidade, formato, palavras verticais, escala, espaçamento, tamanhos, cores;
- **Dendrograma**: sete tipos — vertical (IRaMuTeQ), horizontal, **filograma** (galhos ∝ χ² de cada
  divisão), **colunas com barras de χ²**, **nuvens por classe**, **circular em leque** e **radial**;
  ramos em ângulo reto, diagonais (cladograma) ou curvos; **barrinha de preenchimento** com o % de cada
  classe (cheio/vazio; pílula, cantos suaves ou quadrada; com ou sem contorno; fundo claro, cinza,
  escuro ou sem fundo; cheia em 100% ou na maior classe; **no lugar da caixa, como ponta do dendrograma**, **a caixa da classe vira a
  barrinha, com o nome e o % dentro**, abaixo do nome
  ou no fim das palavras); palavras por
  classe, χ² ao lado, cabeçalhos coloridos, linhas;
- **AFC**: fatores (1×2, 1×3, 2×3), palavras por grupo (0 = só os grupos), pontos exatos com ligação,
  grupos no plano; nome das classes/modalidades no plano: **código curto** (padrão; se repetir, usa
  a abreviação), abreviado até N letras, **número (G1, G2…) com legenda** ou completo; tamanho desses
  nomes;
- **Eixos e grade**, **Rótulos** (tamanhos, valores dentro/fora, inclinação, compostos com
  espaço no lugar de _) e **Título e nota** (texto, tamanho, alinhamento, letra de painel “a”).

**Salvar como meu modelo** guarda o conjunto para todos os projetos; “Usar como padrão” faz os
gráficos novos já nascerem com ele. Trocar o estilo redesenha o gráfico **a partir dos dados da
análise** — os números não mudam. Se o gráfico tiver edições manuais, o programa oferece criar uma
cópia com o novo estilo (o editado é mantido).

Cada elemento é uma camada vetorial (título, rótulos, barras, eixos, nós, arestas, notas).
**Habilitar edição manual** mostra o aviso de responsabilidade uma vez por sessão de edição e
registra a aceitação; antes disso, ferramentas de desenho e comandos de edição ficam desligados.
Depois: selecionar com clique, Ctrl ou área; mover com o mouse ou com as setas (Shift: 10 pontos);
desenhar **texto, retângulo, elipse e linha** (anotações); duplicar (Ctrl+D); excluir (Delete — o
original continua guardado); propriedades conforme o tipo (posição X/Y, texto, fonte, tamanho,
negrito/itálico, contorno das letras e sua cor; espessura e preenchimento para formas); opacidade,
escala, rotação; agrupar/desagrupar (Ctrl+G / Ctrl+Shift+G); ordem das camadas (Home, PgUp, PgDown,
End); alinhar e distribuir; paletas acessíveis (Okabe–Ito, protanopia, deuteranopia, tritanopia,
monocromática) aplicadas na ordem das camadas; renomear, ocultar e bloquear no painel Camadas;
localizar camada pelo nome. Desfazer/refazer e Restaurar original; editar não muda o zoom escolhido.
**Alças como no Inkscape**: arraste uma alça quadrada do canto para aumentar ou diminuir (num texto,
muda o tamanho da fonte); o botão **⟳ Girar** troca pelas alças redondas de girar (Ctrl:
de 15 em 15°); teclado: `>`/`.` aumenta, `<`/`,` diminui, `[` e `]` giram 15°. **Barra da seleção**
(abaixo dos comandos): fonte, tamanho, A−/A+, negrito, itálico, cor, preenchimento e rotação, com
efeito imediato. **Duplo clique num texto** abre a caixa para reescrevê-lo.
Editar a apresentação **não altera os dados** da análise.

Exportação: **SVG** com grupos por camada, contorno das letras (`paint-order="stroke"`) e metadados
(origem, versão original/editada, aceitação do aviso), **PNG** com largura escolhida e **PDF** vetorial.

**Resultado externo**: SVG — objetos vetoriais reais viram camadas (textos convertidos em contornos
pelo exportador chegam como formas; elementos não suportados são relatados). PNG/JPG — a imagem é a
camada-base bloqueada; opcionalmente o OCR local e a reconstrução de conexões (similitude) ou de
barras/ligações (dendrograma) criam camadas por cima, marcadas como **aproximações**: não recuperam
dados nem o texto original.

## 8. Documentação
Log dos processos (automático), Decisões metodológicas (com a origem: pesquisador ou registro
automático — o programa não inventa justificativas), Revisões do corpus (exportáveis) e Relatório
padrão TXT com contagens, regras, compostos, normalização, revisões, análises, limites e o guia de
perguntas para o pesquisador responder. Horários aparecem no fuso local e são gravados em UTC.

## 9. Projetos e migração
Arquivo `.graphoritext` (JSON, esquema 2, textos deduplicados). Projetos das versões 0.1–0.4
(esquema 1) abrem com **migração explícita**: são criados IDs internos e as cópias de corpus das
análises viram revisões compartilhadas; dados, decisões, resultados e gráficos são preservados e o
evento fica no log. Salve para gravar no novo formato. Recuperação automática a cada 10 s, em
segundo plano.

## 10. Temas e acessibilidade
Tema claro (identidade visual da Graphori), escuro e alto contraste/baixa visão (fontes maiores);
navegação por teclado (setas na barra lateral, Tab entre controles, atalhos
de tabela). Largura mínima da janela: ~1.010 px.

## Itens para revisar (botão amarelo no alto)
Quando há pendências, o cabeçalho mostra “N item(ns) para revisar”. Clique nele para ver a lista:
marque **Resolvida** no que você já tratou (sai da contagem e fica registrado no Log dos processos) ou
use **Ir para** para abrir a etapa correspondente. Se a situação mudar, o item volta. Marcar como
resolvida não libera etapas obrigatórias (idioma, compostos, indicação de erros).

## Números no corpus
Em **Corpus**, a opção **Considerar números (ex.: 22) como palavras** faz números como 22, 2020 ou 3,5 entrarem no
vocabulário e nas análises. Desligada (padrão), números são ignorados. Vale para as próximas análises; resultados já
calculados não mudam.

## Órbita lexical (análise própria do GraphoriText)
Escolha uma palavra ou um grupo de palavras de mesmo sentido (o **núcleo**, separadas por vírgula). Um segmento “tem o núcleo”
quando contém qualquer uma delas (as palavras não são fundidas no texto). Para cada palavra marcada, uma tabela 2 × 2 de
segmentos dá coocorrência, esperado, razão, **G²** (log-verossimilhança, medida principal, confiável com palavras raras),
p e p corrigido por Bonferroni, χ², informação mútua (MI), Delta P (direcional) e Jaccard. Fundamentação: medidas de
associação da linguística de corpus (Church e Hanks, 1990; Dunning, 1993; Evert, 2004; redes de colocação de Brezina,
McEnery e Wattam, 2015). Gráfico em seis layouts: raios, órbitas, galáxia, constelação, bolhas e pétalas. Associação não é
causa: leia os trechos (Concordância) antes de interpretar.

## Especificidades: grupos de palavras e palavra em todas as modalidades
Em **Resultados**, com uma execução de especificidades selecionada: **Grupo de palavras × modalidades…** soma as palavras de
um grupo (ex.: direita = bolsonaro, flávio_bolsonaro) e testa, em cada modalidade, se o grupo aparece mais ou menos que o
esperado (especificidade de Lafon e p); o resultado fica na aba **Grupos de palavras (p)**. **Uma palavra em todas as
modalidades…** mostra a tabela de uma palavra em cada modalidade, significativa ou não. Na tela **Gráficos**, **Ver tabelas (p)**
leva direto a essas tabelas.
