# Changelog — GraphoriText

## 0.9.12 — 2026-10-28

- Editor: girar agora é pelo botão **⟳ Girar** na barra da seleção (o segundo clique não alterna mais as alças).
- **Duplo clique num texto** abre a caixa para reescrever o que está escrito.

## 0.9.11 — 2026-10-28

- **Corrigido: o editor de gráficos travava ao abrir** (janela “Não está respondendo”) quando o tamanho salvo da janela
  era mais estreito. A barra da seleção (0.9.9) era uma barra móvel com quebra de linha forçada, que entrava num ciclo
  de reajuste com a disposição salva dos painéis. Agora ela fica fixa no alto da área de desenho.
- Botões A−, A+, N e I da barra da seleção visíveis também no tema escuro.

## 0.9.10 — 2026-10-28

- **Editor mais leve.** Selecionar várias camadas (Ctrl+A, seleção por área, depois de mover, redimensionar ou mudar a
  ordem) sincroniza a lista de camadas uma vez só, em vez de uma vez por camada: em um gráfico de 180 camadas,
  “selecionar tudo” caiu de 0,68 s para 0,08 s e mover com as setas, de 0,73 s para 0,13 s.
- O contorno das letras (halo) é calculado uma vez por texto, e não a cada repintura da tela.
- Limpeza do código: importações e variáveis sem uso retiradas; inicialização explícita na realocação da CHD. Nenhuma
  função foi removida.

## 0.9.9 — 2026-10-28

- **Editor de gráficos: alças como no Inkscape.** Com a edição habilitada, a seleção ganha moldura e alças nos cantos:
  arrastar uma alça quadrada aumenta ou diminui (o canto oposto fica parado; em textos, muda o tamanho da fonte);
  clicar de novo na seleção troca para alças redondas de girar em volta do centro (Ctrl: de 15 em 15°).
- Teclado e menu Objeto: `>`/`.` aumentam 10%, `<`/`,` diminuem 10%, `[` e `]` giram 15°.
- **Barra da seleção**, abaixo da barra de comandos: fonte, tamanho, A−/A+, negrito, itálico, cor do texto/traço,
  preenchimento (com amostra da cor atual) e rotação em graus, com efeito imediato e desfazer.

## 0.9.8 — 2026-10-28

- **Dendrograma: a caixa da classe vira a barrinha.** Novo lugar “A caixa da classe vira a barrinha (nome dentro)”: a
  caixa inteira é o medidor do % de segmentos, com o nome e o % escritos dentro (sobre a parte cheia quando cabem; senão,
  sobre a parte vazia). Funciona nos tipos vertical, horizontal e circulares, com ou sem contorno.
- Nova opção **Cor do contorno da barrinha**: cor da classe ou cor das linhas da árvore.
- Modelos prontos “Caixa-barrinha (reta, fundo escuro)” e “Caixa-barrinha (pílula com contorno)”.
- O contorno das barrinhas altas fica com espessura limitada (até 3,5).

## 0.9.7 — 2026-10-28

- **Dendrograma: barrinhas de preenchimento das classes.** Cada classe pode ganhar uma barrinha deitada que enche
  conforme o % de segmentos (parte cheia e parte vazia), em todos os tipos de dendrograma. Opções em Estilo → Forma:
  formato (arredondada/pílula, cantos suaves, quadrada), contorno, fundo da parte vazia (claro da cor da classe,
  cinza, escuro ou sem fundo), escala (100% dos segmentos ou a maior classe), lugar (**no lugar da caixa da classe,
  como a própria ponta do dendrograma**; abaixo do nome da classe; ou no fim da lista de palavras) e espessura.
- Modelos prontos “Barrinhas na ponta (sem caixa)”, “Barrinhas (pílula com contorno)” e “Barrinhas (quadradas,
  fundo escuro)”.
- A barrinha antiga (trilho + barra relativa à maior classe) foi substituída pela nova; projetos antigos com a opção
  ligada passam a mostrar a barrinha nova.

## 0.9.6 — 2026-10-27

- **Especificidades: grupos de palavras × modalidades.** Em Resultados, “Grupo de palavras × modalidades…” soma um
  conjunto de palavras (ex.: direita = bolsonaro, flávio_bolsonaro) e testa, em cada modalidade da variável, se o
  grupo aparece mais ou menos que o esperado (lei hipergeométrica de Lafon, especificidade e p). Os grupos ficam na
  aba “Grupos de palavras (p)”, são salvos no projeto e entram no Log.
- “Uma palavra em todas as modalidades…”: a tabela de especificidades de uma palavra em cada modalidade, significativa
  ou não, como no IRaMuTeQ.
- Tela Gráficos: botão **Ver tabelas (p)**, que abre em Resultados as tabelas da análise do gráfico.
- As especificidades passam a guardar as contagens por modalidade (necessárias para os grupos).

## 0.9.5 — 2026-10-27

- A análise nova ganhou nome: **Órbita lexical** (núcleo de associação). O núcleo fica no centro e as palavras
  associadas “orbitam” em volta.
- **Estatística mais robusta**: a medida principal passa a ser a **log-verossimilhança G²** (Dunning, 1993), confiável
  também para palavras pouco frequentes, com p corrigido por Bonferroni; continuam o χ² (para comparar com o
  IRaMuTeQ) e entram a **informação mútua** (Church e Hanks, 1990) e o **Delta P** direcional (Brezina, McEnery e
  Wattam, 2015). No gráfico, escolha qual medida define a força.
- **Seis layouts** do gráfico: raios, órbitas (anéis de força), **galáxia** (céu escuro, estrelas, braços
  espirais), **constelação** (carta celeste), **bolhas** e **pétalas**; modelos prontos Galáxia, Constelação, Órbitas,
  Bolhas e Pétalas no painel Estilo.
- Manual: capítulo 11.7 reescrito em etapas, com como ler o resultado, por que a análise se sustenta
  estatisticamente, por que é relevante, limites, referências e a galeria dos seis layouts.

## 0.9.4 — 2026-10-27

- **Corpus: “Considerar números (ex.: 22) como palavras”.** Ligado, números (22, 2020, 3,5, 13.146) entram no
  vocabulário e nas análises; desligado (padrão), são ignorados, como antes. A opção é do projeto, vale para as
  próximas análises (inclusive as feitas em processo separado) e fica no Log dos processos.
- **Nova análise: Núcleo de associação** (chamada de Órbita lexical a partir da 0.9.5) (não existe no IRaMuTeQ). O pesquisador escolhe uma palavra ou um grupo
  de palavras (o núcleo, tratado como uma unidade só) e o programa mostra quais palavras aparecem junto dele nos
  segmentos de texto mais que o acaso: coocorrência, esperado, razão, Jaccard, χ² com sinal (atração/repulsão),
  p e p corrigido por Bonferroni. Gráfico: o núcleo numa esfera central e as associadas em volta (mais forte = mais
  perto, maior e com ligação mais grossa), com modelos de estilo e ajustes próprios.

## 0.9.3 — 2026-10-27

- O botão amarelo **“N item(ns) para revisar”** agora é clicável: abre a lista de pendências, com
  **Resolvida** (o item sai da contagem e a decisão vai para o Log dos processos) e **Ir para** (abre a
  etapa onde a pendência se resolve). Se a situação mudar, o item volta; marcar como resolvida não libera
  etapas obrigatórias.

## 0.9.2 — 2026-10-20

### Visual padrão Graphori
- A interface segue a identidade das ferramentas Graphori (como o GraphoriStat): branco e cinzas, navegação
  lateral clara com o item ativo marcado por uma borda escura e os quatro fantasminhas ao pé, botões principais
  escuros, faixa “Próxima etapa” com borda amarela e avisos em tons suaves. A cor fica no logo, nos fantasminhas
  e nos dados.
- O logo, os fantasminhas e o sunburst ao fundo das telas são desenhados a partir de SVG: ficam nítidos em
  qualquer tamanho e escala de tela.
- Temas: **Claro**, **Escuro** e **Alto contraste / baixa visão**. Uma preferência de tema com o nome antigo
  volta ao Claro.
- Textos do programa, documentos e projeto de exemplo sem os nomes de versões anteriores. Projetos e
  preferências gravados pelas versões anteriores continuam abrindo.

## 0.9.1 — 2026-10-20

### Novo nome: GraphoriText
- O programa passa a se chamar **GraphoriText**, um projeto Graphori: janela, menus, executável
  (`GraphoriText.exe`), instalador (`GraphoriText-0.9.1-setup.exe`), atalho, manual e documentos.
- **Identidade visual nova**, tirada do logo oficial: logo completo no cabeçalho e na tela Início (versão
  de letras brancas nos temas escuros), ícone do funil com as letras, marca d’água do sunburst e cores da
  marca — azul #4889DF, rosa #E13C88, amarelo #EEB143 e verde #54C054 sobre grafite — no tema, na paleta
  “Marca GraphoriText” e no modelo de gráfico “GraphoriText (padrão)”.
- Projetos agora usam a extensão **.graphoritext**. Projetos das versões anteriores continuam abrindo; o tema, os
  modelos de gráfico salvos, o modelo padrão e a recuperação automática são trazidos automaticamente.
- O instalador vai para `…\Programs\GraphoriText`, troca o atalho antigo da área de trabalho pelo novo e
  substitui o registro da versão anterior em “Aplicativos instalados”.
- Menu Ajuda: **Manual do GraphoriText (PDF)**, que acompanha o programa.

## 0.9.0 — 2026-10-16

### Editor de gráficos em janela própria (no estilo Inkscape/BioRender)
- A tela **Gráficos** passa a mostrar a lista de gráficos (com miniaturas) e uma prévia grande; **Abrir no
  editor** (ou duplo clique) abre a edição numa **janela separada**, que pode ir para outro monitor.
- Janela do editor: menus (Arquivo, Editar, Objeto, Exibir, Ferramentas), barra de comandos com ícones,
  **caixa de ferramentas** à esquerda (selecionar, mover a vista, zoom, texto, retângulo, elipse, linha),
  página branca com sombra sobre fundo cinza, **painéis encaixáveis** à direita (Estilo, Propriedades,
  Camadas, Sobre o gráfico) e barra de estado com seleção, posição do cursor e zoom. Painéis podem ser
  arrastados, agrupados em abas ou soltos; a arrumação fica guardada.
- O **painel Estilo** aplica modelos e ajustes direto no desenho (a página é a prévia); as miniaturas dos
  modelos são desenhadas aos poucos, sem travar. A janela grande “Estilo e modelo” continua em Exibir.
- Novas operações: desenhar texto, retângulo, elipse e linha (anotações); duplicar (Ctrl+D); excluir
  (Delete); mover com as setas; selecionar tudo; posição X/Y e contorno das letras em Propriedades;
  atalhos de zoom; editar não muda mais o zoom escolhido.

### AFC
- Nomes das classes/modalidades no plano: **código curto** (padrão), abreviado (até N letras),
  **número com legenda** (G1, G2…) ou completo; tamanho desses nomes ajustável; 0 palavras = só os grupos.
- Resultados das especificidades: nova aba **Listas por modalidade (p)** (frequência na modalidade e no
  total, esperado, percentual, especificidade, **p** e situação; só p ≤ 0,05).
- **AFC (coordenadas)** da CHD e das especificidades com **p**, **contribuição** (Ctr1–3, %) e **cos²**
  (Cos2_1–3). As exportações dessas tabelas ganham a aba Leia-me explicando as colunas.

### Dendrograma da CHD: sete tipos
- Vertical (IRaMuTeQ), horizontal, **filograma** (galhos ∝ χ² de cada divisão), **colunas com barras de
  χ²**, **nuvens por classe**, **circular em leque** e **radial**; ramos em ângulo reto, diagonais
  (cladograma) ou curvos; barras opcionais com o % de segmentos de cada classe.

### Similitude
- Ligações **retas, curvas, arcos, em S, cotovelo e cotovelo arredondado**, com **grau de curvatura**
  (0–100%) e lado das curvas (alternado, fixo, para fora ou para dentro do centro).
- Fundo das palavras: **contorno justo nas letras** (padrão) em vez do retângulo branco — tapa só o
  pedaço das ligações que encosta nas letras; acompanha a cor dos halos. Também: cápsula justa ou o
  retângulo antigo. Vale também para a AFC. No SVG, o contorno vai como `paint-order="stroke"`.

### Outros
- Manual em PDF 0.9.0: capítulo 13 reescrito (tela Gráficos, janela do editor, painel Estilo,
  ferramentas e atalhos), tipos de dendrograma, ligações e fundo das palavras, listas com p e nomes
  curtos na AFC.

## 0.8.2 — 2026-10-16

### Mais espaço para a planilha
- Botão **Ampliar planilha** em todas as telas com tabela (Corpus, Vocabulário, Dados gerais, Compostos,
  Erros e variantes, Verificar, Concordância, Resultados, Log, Decisões, Revisões e janela de palavras das
  análises): esconde título, faixa Próxima etapa, quadros de parâmetros e botões de decisão. **F11** alterna.
- Botão **Contexto** (Compostos; Erros e variantes) mostra/esconde o painel de ocorrências.
- Com os botões ocultos, as decisões ficam no **botão direito do mouse** sobre a planilha.
- Cada tela lembra o modo ampliado, o painel de contexto e o tamanho das divisórias.

### Importar planilhas editadas fora do programa
- **Corpus**: “Importar planilha editada…” atualiza textos e variáveis pelo ID, acrescenta variáveis e
  textos novos; nada é excluído; uma operação só, que pode ser desfeita.
- **Compostos** e **Erros e variantes**: “Importar…” traz decisões (Confirmado/Rejeitado/Pendente ou
  Sim/Não; Aplicar/Manter/Pendente, Destino final, Justificativa); termos novos entram como do pesquisador.
- **Janela de palavras**: “Importar seleção…” (Palavra + Selecionada, ou lista para marcar/desmarcar).
- **Lista de stopwords**: aceita XLSX/CSV além de TXT.
- Prévia obrigatória (alterações e linhas não aplicadas, com o motivo) e “Desfazer esta importação”.
- Leitura tolerante: XLSX/CSV/TXT, vírgula/ponto e vírgula/tabulação, UTF-8 ou codificação antiga do
  Windows, nomes de coluna sem depender de acento/maiúsculas, IDs que o Excel transformou em número,
  textos longos divididos em “(parte 2)…” reunidos de volta, aba Leia-me ignorada.

### Outros
- Marca d’água ao fundo das telas.
- Recuperação automática robusta: arquivo temporário único (duas janelas abertas não colidem) e falhas de
  tarefas de fundo aparecem no rodapé, sem janela repetida a cada 10 s.
- Manual em PDF 0.8.2: seções “Mais espaço para a planilha” e “Editar fora do programa e trazer de volta”.

## 0.8.1 — 2026-10-16

- Linguagem: a faixa de orientação passa a se chamar **“Próxima etapa”** e as instruções dos compostos
  usam “Etapa 1 de 3”, “Etapa 2 de 3”… (em vez de “passo”).
- Botões padrão do Qt em português em todas as janelas (Salvar, Cancelar, Sim, Não, Abrir…): a
  tradução pt-BR do Qt é carregada ao iniciar e vai junto no executável.
- Manual em PDF (`Manual_GraphoriText_0.8.1.pdf`) com tutorial ilustrado de limpeza e preparação do corpus
  (quatro formas de entrada, limpeza do texto, compostos, erros e variantes, stopwords) e glossário;
  corpus didático em `Corpus_tutorial` (DOCX, TXT, PDF, consolidado, XLSX e IRaMuTeQ).

## 0.8.0 — 2026-10-16

### Análises do IRaMuTeQ
- **CHD — Classificação Hierárquica Descendente (método de Reinert)** sobre segmentos de texto:
  bipartições sucessivas da maior classe (AFC + χ² + realocação), classes terminais e tamanho
  mínimo configuráveis, % de segmentos classificados, perfis (χ², p, % na classe), segmentos
  típicos, classe de cada segmento. Gráficos: **dendrograma** (vertical como no IRaMuTeQ ou
  horizontal, palavras de cada classe pelo χ²) e **AFC das classes**. No corpus de 77 textos
  (36,5 mil segmentos) leva ~8 s.
- **Especificidades e AFC** por variável: especificidade de Lafon (hipergeométrica) para cada forma
  e modalidade e plano fatorial formas × modalidades.
- **Nuvem de palavras** e **estatísticas textuais** (textos, ocorrências, formas, hápax e gráfico
  de Zipf).
- Seis cartões em Escolher análise; cada análise pode gerar mais de um gráfico; novas tabelas de
  resultados exportáveis; relatório TXT inclui as classes da CHD.

### Gráficos
- Similitude e AFC: **as linhas passam por trás das palavras** — cada palavra tem um fundo que
  reproduz o que está atrás dela (inclusive halos sobrepostos), sem caixas visíveis; os halos
  envolvem as palavras inteiras.
- Novas cores editáveis: título/letra do painel, palavras, valores, eixos, legenda, índices das
  arestas, fundo das palavras, linhas da árvore (todas as de texto com opção “automático”).
- Todos os 11 modelos (Nature, Science, Lancet, NEJM, IRaMuTeQ clássico…) valem para os novos
  gráficos; galeria com o corpus real em `Galeria_de_graficos.html`.
- Paleta “Tons de cinza” mais escura (legível como texto); p-valores mostrados como “< 0,0001”.

## 0.7.0 — 2026-10-15

### Modelos estilísticos dos gráficos
- Novo botão **Estilo e modelo…** no editor: galeria com miniaturas, prévia ao vivo e todos os
  ajustes em abas (41 parâmetros no gráfico de barras, 45 no de rede).
- 13 modelos por tipo de gráfico: GraphoriText, Nature, Science, The Lancet, NEJM, Minimalista
  (Tufte), Gradiente Viridis, Apresentação (fundo escuro), Impressão P&B, Acessível (Okabe–Ito),
  IRaMuTeQ clássico, mais Pirulito moderno e Colorido arredondado (barras) ou Halos de
  comunidades e Rede orgânica (rede).
- Barras: horizontais, colunas, pirulito ou pontos; cantos arredondados; gradiente, uma cor por
  palavra ou destaque das primeiras; eixos (L, caixa, só um, nenhum), grade, valores dentro/fora,
  rótulos inclinados; números com separador de milhar.
- Rede: comunidades de palavras (Louvain) com cores, halos e legenda; arestas curvas; gradientes;
  palavras que se afastam automaticamente para não se sobrepor (e diminuem se não couberem).
- Paletas novas: Nature (NPG), Science (AAAS), The Lancet, NEJM, JAMA, Tableau 10, Pastel, Neon,
  Arco-íris clássico (R), Viridis, Magma, Azuis, Verde-azulado, Tons de cinza; cada cor editável.
- Modelos do usuário: salvar, excluir e definir como padrão para gráficos novos.
- Trocar o estilo redesenha a partir dos dados da análise (números inalterados); gráficos com
  edição manual podem ganhar uma cópia com o novo estilo.

### Editor e exportação
- Textos ancorados (alinhados à direita/centro) e linhas tracejadas, também no SVG
  (`text-anchor`, `dominant-baseline`, `stroke-dasharray`) e na importação de SVG.
- Fundo do gráfico como camada bloqueada; a exportação usa exatamente a área da figura; PNG com
  fundo transparente quando o estilo não tem fundo.
- Margens e anti-sobreposição medidos com a métrica real da fonte.

## 0.6.0 — 2026-10-15

### Ordem do método
- O programa segue a ordem **idioma → termos compostos → indicação de possíveis erros de redação e
  variantes → indicação de stopwords → análise**. Escolher análise só libera o método quando os
  passos anteriores foram feitos e, se faltar algum, diz qual é e leva até ele.
- A indicação de erros de redação passou a ser obrigatória (aplicar correções continua opcional).
  A etapa “Normalização” chama-se agora **Erros e variantes**.

### Idioma
- A janela Importar material pede o idioma (Português, Inglês, Português e inglês); o botão de
  importar só é liberado depois da escolha. Também em Ferramentas → Idioma do corpus.
- O idioma ajusta as regras: variantes de acento e de gênero só em português; plural do inglês
  (-ies→-y, -es, -s). Trocar o idioma refaz a indicação de erros.

### Stopwords
- Lista padrão português + inglês ampliada (1.497 palavras), copiada para o projeto; pode ser
  vista, trocada por outro TXT ou restaurada em Ferramentas → Lista de palavras vazias.
- Na seleção de palavras de cada análise, as stopwords aparecem em aba própria, **indicadas para
  remoção** (desmarcadas, podem ser remarcadas). Negações ficam mantidas; compostos nunca são
  stopwords. A execução registra idioma, lista usada e quantas foram removidas.

### Desempenho e clareza
- Busca de possíveis erros vetorizada: 312 s → 8 s no corpus de 77 textos, com resultado idêntico
  (sem numpy, usa o cálculo anterior).
- A lista de erros e variantes abre filtrada em erros/variantes prováveis; os termos raros ficam à
  parte, no filtro.

## 0.5.4 — 2026-10-15

Ajustes encontrados no teste de usabilidade com usuário leigo (corpus de 77 textos).

- Janela de palavras da análise abre em ~1 s (antes ~5 s sem nenhum sinal na tela): a tabela
  não é mais reordenada inteira ao abrir.
- Janela de palavras com instrução em linguagem simples ("as palavras marcadas entram nesta
  análise…"), abas "Palavras de conteúdo e compostos" / "Palavras funcionais", botões "Marcar as
  listadas" / "Desmarcar as listadas"; o contador diz quantas palavras irão de fato ao gráfico
  (ex.: "26.124 marcadas • o grafo usará as 60 mais frequentes").
- Letras soltas (ex.: "p" de páginas) começam desmarcadas.
- Grafo de similitude legível: disposição sem amontoar nós nas bordas, desenho ajustado à área
  sob o título, rótulos maiores e em negrito para os termos mais frequentes.
- Sem códigos técnicos na tela: base descrita como "Corpus preparado (compostos unidos)"; o painel
  do editor mostra "Sobre este gráfico" em texto legível em vez de JSON.

## 0.5.3 — 2026-10-15

### Janelas
- Todas as janelas de diálogo (Importar material, termos da análise, fichas, prompts, texto
  integral etc.) agora têm botões de **minimizar, maximizar e fechar** e podem ser redimensionadas.
- O tamanho inicial de cada janela respeita a área útil da tela (sem a barra de tarefas) e ela abre
  centralizada; antes, em telas de ~720 px de altura, a parte de baixo ficava fora da tela.
- A janela principal passou a caber em telas baixas (altura mínima 716 → 591 px): a página Início
  rola e os painéis do editor de gráficos e da verificação podem encolher.

## 0.5.2 — 2026-10-15

### Clareza para o usuário
- Faixa **"Próximo passo"** no topo de cada tela: diz em linguagem simples onde você está, o que
  fazer agora e oferece um botão para a ação seguinte (muda conforme o estado do projeto).
- Exportação de tabelas: confirmação ao final com o que foi gravado, explicação das colunas e
  botões **Abrir arquivo** / **Abrir pasta**; XLSX com aba **Leia-me** explicando o arquivo (o que é,
  significado de cada coluna, base usada, escopo, data).
- Vocabulário: a coluna Categoria passa a informar o tipo da palavra (de conteúdo, funcional —
  artigo/preposição/pronome/conjunção — ou composto). Antes repetia "Revisão de compostos
  pendente" em todas as linhas, um aviso de estado que não dizia nada sobre a palavra.
- Base ativa descrita em linguagem direta ("Corpus importado (compostos ainda não revisados)").
- Exportar uma tabela/seleção vazia avisa em vez de gravar um arquivo vazio.

## 0.5.1 — 2026-10-15

### Exportação de tabelas
- **Corrigida a lentidão extrema da exportação em XLSX**: com o vocabulário do corpus de 77 textos
  (61.887 formas) levava 409 s porque a planilha era consultada por inteiro a cada linha gravada
  (custo quadrático). Agora a gravação é em fluxo: 1,3 s no motor e ≈2,2 s pela interface.
- Tabelas grandes em XLSX são gravadas em processo separado; a interface continua respondendo
  (maior pausa medida: 0,05 s).
- Exportações informam progresso real, podem ser canceladas e gravam primeiro num arquivo
  temporário: um cancelamento ou erro nunca deixa arquivo pela metade.

### Interface
- Indicador discreto de atividade no rodapé: nome da tarefa (ex.: "Exportando vocabulário em
  XLSX"), barra fina, percentual e "Cancelar" como link; animado enquanto a tarefa ainda não
  informou percentual. Tarefas silenciosas (recuperação automática) não acendem o indicador.
- Removido `workflow.py`, código legado da 0.4 sem uso.

## 0.5.0 — 2026-10-15

### Tratamento de corpus (entrada, normalização, fichas e IRaMuTeQ)
- Entrada de material bruto (PDF com OCR local por página, DOCX, TXT com detecção de codificação,
  XLSX/CSV com escolha de aba e colunas, arquivo consolidado, saída do NotebookLM) com prévia
  editável da interpretação antes de importar.
- Normalização controlada (possíveis erros, aglutinações, variantes gráficas, de acentuação, de
  número e de gênero, termos raros) com revisão, validação de regras e revisão própria.
- Integração opcional com o NotebookLM por arquivos (prompts, TXT de sugestões, triagem), fichas
  documentais vinculadas por ID, conversão de fichas TXT/ZIP em XLSX, numeração de PDFs.
- Verificação e exportação no formato IRaMuTeQ com tabela de correspondência de IDs.
- Importação de gráficos externos (SVG em camadas reais; PNG com reconstrução aproximada de
  palavras, conexões e barras) no editor vetorial.

### Projeto e dados (esquema 2)
- Revisões imutáveis compartilhadas (origem, preparação, normalização, entradas de análises);
  textos deduplicados no arquivo; IDs internos estáveis por linha.
- Invalidação seletiva: editar IDs/variáveis não desfaz a preparação; editar texto marca as etapas
  dependentes como desatualizadas, com resultados históricos preservados.
- Migração explícita de projetos 0.1–0.4.
- XLSX: limite de 32.767 caracteres nunca é contornado em silêncio; divisão em colunas de
  continuação só por escolha explícita.

### Compostos, análises e gráficos
- Varredura por níveis com poda (menos memória e tempo), todos os candidatos acessíveis por
  página/busca, PMI e Dice como evidência, contexto integral, termos editáveis.
- Lista funcional ampliada (num, numa, dum, duma, nesse/neste…, mas, porém).
- Similitude por coocorrência em segmentos (método próprio documentado); configurações por método.
- Editor: renomear, ocultar, bloquear, ordem, agrupar, alinhar/distribuir, propriedades por tipo,
  paletas acessíveis, PNG com resolução configurável, PDF vetorial, metadados de edição.

### Interface e desempenho
- Navegação por etapas, página inicial por estágio de pesquisa, estado do projeto e pendências no
  cabeçalho, temas claro/escuro/alto contraste.
- Motores pesados em processo separado, cancelamento cooperativo, progresso limitado; interface
  responsiva durante cálculos (ver `dev/docs/DESEMPENHO.md` (pasta do projeto)).
- Executável Windows (PyInstaller, pasta única) e instalador Inno Setup; `--autoteste`.

## 0.4.0
Versão recebida (compostos revisados e seleção por análise). Ver histórico no README dessa versão.
