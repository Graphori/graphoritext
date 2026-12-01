"""Modelos estilísticos dos gráficos do GraphoriText.

Um *estilo* é um dicionário de parâmetros de apresentação (fonte, cores, eixos, formas, rótulos…).
Os construtores abaixo desenham o gráfico a partir dos dados da análise e do estilo, produzindo as
camadas vetoriais editáveis de ``graphics``. Trocar de estilo regenera só a apresentação: os
números continuam os da análise.

``PARAMS`` descreve cada parâmetro (grupo, rótulo, tipo e limites) e é usado pela janela
"Estilo e modelo" para montar o formulário; ``TEMPLATES`` reúne os modelos prontos.
"""
import copy
import math
from collections import defaultdict

import graphics as G
from core import LEGACY

KINDS = {'frequências': 'Frequências (barras)', 'similitude': 'Similitude (rede)', 'nuvem': 'Nuvem de palavras',
         'dendrograma': 'Dendrograma da CHD', 'afc': 'AFC (plano fatorial)', 'zipf': 'Distribuição de Zipf', 'nucleo': 'Órbita lexical (núcleo de associação)'}

CANVAS = {'Paisagem 10:7': (1000, 700), 'Larga 16:9 (slides)': (1120, 630), 'Quadrada 1:1': (820, 820),
          'Retrato 4:5': (800, 1000), 'Coluna de revista (estreita)': (700, 600), 'Página dupla (larga e baixa)': (1200, 620)}

# Paletas sequenciais são usadas como rampa (gradientes); as demais, como cores categóricas.
SEQUENTIAL = {'Viridis', 'Magma', 'Azuis', 'Verde-azulado'}
G.PALETTES.update({
    'Nature (NPG)': ['#E64B35', '#4DBBD5', '#00A087', '#3C5488', '#F39B7F', '#8491B4', '#91D1C2', '#DC0000', '#7E6148', '#B09C85'],
    'Science (AAAS)': ['#3B4992', '#EE0000', '#008B45', '#631879', '#008280', '#BB0021', '#5F559B', '#A20056', '#808180'],
    'The Lancet': ['#00468B', '#ED0000', '#42B540', '#0099B4', '#925E9F', '#FDAF91', '#AD002A', '#ADB6B6'],
    'NEJM': ['#BC3C29', '#0072B5', '#E18727', '#20854E', '#7876B1', '#6F99AD', '#FFDC91', '#EE4C97'],
    'JAMA': ['#374E55', '#DF8F44', '#00A1D5', '#B24745', '#79AF97', '#6A6599', '#80796B'],
    'Tableau 10': ['#4E79A7', '#F28E2B', '#E15759', '#76B7B2', '#59A14F', '#EDC948', '#B07AA1', '#FF9DA7', '#9C755F', '#BAB0AC'],
    'Pastel': ['#8DD3C7', '#BEBADA', '#FB8072', '#80B1D3', '#FDB462', '#B3DE69', '#FCCDE5', '#BC80BD'],
    'Neon (fundo escuro)': ['#22D3EE', '#F472B6', '#A3E635', '#FBBF24', '#A78BFA', '#FB7185', '#34D399', '#60A5FA'],
    'Arco-íris clássico (R)': ['#FF0000', '#FFAA00', '#AAFF00', '#00FF00', '#00FFAA', '#00AAFF', '#0000FF', '#AA00FF', '#FF00AA'],
    'Viridis': ['#440154', '#482878', '#3E4A89', '#31688E', '#26828E', '#1F9E89', '#35B779', '#6DCD59', '#B4DE2C', '#FDE725'],
    'Magma': ['#000004', '#1C1044', '#4F127B', '#812581', '#B5367A', '#E55064', '#FB8761', '#FEC287', '#FCFDBF'],
    'Azuis': ['#DEEBF7', '#C6DBEF', '#9ECAE1', '#6BAED6', '#4292C6', '#2171B5', '#08519C', '#08306B'],
    'Verde-azulado': ['#D5EEF0', '#A8DCE2', '#6FC2CD', '#3AA3B3', '#168A9B', '#0E6B78', '#0B5A50'],
    'Tons de cinza': ['#111111', '#3A3A3A', '#5C5C5C', '#7A7A7A', '#969696', '#AAAAAA'],
})

EDGE_STYLES = ['Retas', 'Curvas', 'Arcos', 'Curvas em S', 'Cotovelo (ortogonal)', 'Cotovelo arredondado']
EDGE_DIRECTIONS = ['Alternada', 'Sempre para um lado', 'Sempre para o outro lado', 'Para fora do centro', 'Para dentro do centro']
# Fundo das palavras: o contorno justo acompanha o desenho de cada letra e tapa o mínimo das ligações
BAR_SHAPES = ['Arredondada (pílula)', 'Cantos suaves', 'Quadrada']
BAR_TRACKS = ['Fundo claro da cor da classe', 'Fundo cinza', 'Fundo escuro (mais contraste)', 'Sem fundo']
BAR_SCALES = ['A classe tem 100% dos segmentos', 'A classe é a maior']
BAR_PLACES = ['Logo abaixo do nome da classe', 'No lugar da caixa (a barrinha é a ponta)', 'A caixa da classe vira a barrinha (nome dentro)',
              'No fim da lista de palavras']
BAR_TIP = BAR_PLACES[1]
BAR_BOX = BAR_PLACES[2]
BAR_OUTLINE_COLORS = ['Cor da classe', 'Cor das linhas da árvore']
DENDRO_LAYOUTS = ['Vertical (como o IRaMuTeQ)', 'Horizontal', 'Filograma (galhos proporcionais ao χ²)', 'Colunas com barras de χ²',
                  'Nuvens por classe', 'Circular (leque)', 'Radial (sol)']
AFC_NAMES = ['Nome completo', 'Abreviado (até N letras)', 'Código curto (1ª parte do nome)', 'Número (G1, G2…) com legenda']
LABEL_BG_MODES = ['Contorno justo nas letras', 'Faixa justa (cápsula)', 'Retângulo']

# (grupo, chave, rótulo, tipo, opções/limites, a que gráfico se aplica: None = todos)
PARAMS = [
    ('Geral', 'canvas', 'Proporção da figura', 'choice', list(CANVAS), None),
    ('Geral', 'background', 'Cor de fundo', 'color_or_none', None, None),
    ('Geral', 'font_family', 'Fonte', 'font', None, None),
    ('Geral', 'text_color', 'Cor do texto', 'color', None, None),
    ('Título e nota', 'title_show', 'Mostrar título', 'bool', None, None),
    ('Título e nota', 'title_text', 'Texto do título (vazio = automático)', 'text', None, None),
    ('Título e nota', 'title_size', 'Tamanho do título', 'int', (6, 72), None),
    ('Título e nota', 'title_bold', 'Título em negrito', 'bool', None, None),
    ('Título e nota', 'title_align', 'Alinhamento do título', 'choice', ['Esquerda', 'Centro'], None),
    ('Título e nota', 'panel_letter', 'Letra do painel (ex.: a, b, A)', 'text', None, None),
    ('Título e nota', 'panel_size', 'Tamanho da letra do painel', 'int', (8, 72), None),
    ('Título e nota', 'note_show', 'Mostrar nota do método', 'bool', None, None),
    ('Título e nota', 'note_size', 'Tamanho da nota', 'int', (6, 30), None),
    ('Título e nota', 'note_color', 'Cor da nota', 'color', None, None),
    ('Cores', 'palette', 'Paleta', 'palette', None, None),
    ('Cores', 'colors', 'Cores (clique para trocar)', 'colors', None, None),
    ('Cores', 'title_color', 'Cor do título e da letra do painel', 'color_or_auto', None, None),
    ('Cores', 'label_color', 'Cor das palavras', 'color_or_auto', None, None),
    ('Cores', 'value_color', 'Cor dos valores nas barras', 'color_or_auto', None, 'frequências'),
    ('Cores', 'tick_color', 'Cor dos números e títulos dos eixos', 'color_or_auto', None, ('frequências', 'zipf', 'afc')),
    ('Cores', 'legend_color', 'Cor do texto da legenda', 'color_or_auto', None, ('similitude', 'afc', 'nuvem')),
    ('Cores', 'edge_label_color', 'Cor do índice nas arestas', 'color_or_auto', None, 'similitude'),
    # Frequências
    ('Forma', 'freq_form', 'Tipo de gráfico', 'choice', ['Barras horizontais', 'Colunas verticais', 'Pirulito (lollipop)', 'Pontos (dot plot)'], 'frequências'),
    ('Forma', 'sort', 'Ordem das palavras', 'choice', ['Maior primeiro', 'Menor primeiro', 'Alfabética'], 'frequências'),
    ('Forma', 'bar_thickness', 'Espessura das barras (% do espaço)', 'int', (10, 100), 'frequências'),
    ('Forma', 'bar_radius', 'Arredondamento da ponta das barras', 'int', (0, 30), 'frequências'),
    ('Forma', 'marker_size', 'Tamanho dos pontos (pirulito/pontos)', 'int', (2, 30), ('frequências', 'afc', 'zipf')),
    ('Cores', 'color_mode', 'Colorir barras', 'choice', ['Cor única', 'Gradiente pelo valor', 'Uma cor por palavra', 'Destacar as primeiras'], 'frequências'),
    ('Cores', 'highlight_n', 'Quantas destacar', 'int', (1, 100), 'frequências'),
    ('Cores', 'muted_color', 'Cor das não destacadas', 'color', None, 'frequências'),
    ('Cores', 'bar_outline', 'Contorno das barras', 'color_or_none', None, 'frequências'),
    ('Cores', 'bar_outline_width', 'Espessura do contorno', 'float', (0, 8), 'frequências'),
    ('Eixos e grade', 'axes', 'Eixos', 'choice', ['Esquerda e base (L)', 'Só o eixo das palavras', 'Só o eixo dos valores', 'Caixa completa', 'Nenhum'], 'frequências'),
    ('Eixos e grade', 'axis_color', 'Cor dos eixos', 'color', None, ('frequências', 'afc', 'zipf')),
    ('Eixos e grade', 'axis_width', 'Espessura dos eixos', 'float', (0, 8), ('frequências', 'afc', 'zipf')),
    ('Eixos e grade', 'ticks', 'Números no eixo de valores', 'bool', None, 'frequências'),
    ('Eixos e grade', 'zipf_ticks', 'Números nos eixos (escala logarítmica)', 'bool', None, 'zipf'),
    ('Eixos e grade', 'tick_marks', 'Tracinhos de marcação', 'bool', None, 'frequências'),
    ('Eixos e grade', 'grid', 'Linhas de grade', 'bool', None, ('frequências', 'zipf')),
    ('Eixos e grade', 'grid_color', 'Cor da grade', 'color', None, ('frequências', 'zipf')),
    ('Eixos e grade', 'grid_dash', 'Grade tracejada', 'bool', None, ('frequências', 'zipf')),
    ('Eixos e grade', 'value_title', 'Título do eixo de valores', 'text', None, 'frequências'),
    ('Rótulos', 'label_size', 'Tamanho das palavras', 'int', (6, 48), ('frequências', 'zipf')),
    ('Rótulos', 'tick_size', 'Tamanho dos números do eixo', 'int', (6, 36), ('frequências', 'zipf', 'afc')),
    ('Rótulos', 'value_labels', 'Valores nas barras', 'choice', ['Fora da barra', 'Dentro da barra', 'Não mostrar'], 'frequências'),
    ('Rótulos', 'value_size', 'Tamanho dos valores', 'int', (6, 36), 'frequências'),
    ('Rótulos', 'label_rotation', 'Inclinação das palavras (colunas verticais)', 'int', (0, 90), 'frequências'),
    # Similitude
    ('Rede', 'node_shape', 'Nós', 'choice', ['Círculos', 'Só palavras'], 'similitude'),
    ('Rede', 'node_min', 'Raio mínimo do nó', 'float', (0, 60), 'similitude'),
    ('Rede', 'node_max', 'Raio máximo do nó', 'float', (0, 80), 'similitude'),
    ('Rede', 'node_outline', 'Contorno dos nós', 'color_or_none', None, 'similitude'),
    ('Rede', 'node_outline_width', 'Espessura do contorno dos nós', 'float', (0, 8), 'similitude'),
    ('Rede', 'edge_style', 'Formato das ligações (tentáculos)', 'choice', EDGE_STYLES, 'similitude'),
    ('Rede', 'edge_curvature', 'Grau de curvatura (%)', 'int', (0, 100), 'similitude'),
    ('Rede', 'edge_direction', 'Lado para onde as curvas se dobram', 'choice', EDGE_DIRECTIONS, 'similitude'),
    ('Rede', 'edge_min', 'Espessura mínima da aresta', 'float', (0.1, 20), 'similitude'),
    ('Rede', 'edge_max', 'Espessura máxima da aresta', 'float', (0.1, 40), 'similitude'),
    ('Rede', 'edge_opacity', 'Opacidade das arestas (%)', 'int', (5, 100), 'similitude'),
    ('Rede', 'declutter', 'Afastar palavras sobrepostas', 'bool', None, ('similitude', 'afc')),
    ('Rede', 'spread', 'Espaçamento entre palavras', 'int', (0, 40), ('similitude', 'afc')),
    ('Rede', 'auto_fit', 'Diminuir palavras que não couberem', 'bool', None, ('similitude', 'afc')),
    ('Rede', 'label_bg', 'Palavras à frente das linhas (fundo atrás da palavra)', 'bool', None, ('similitude', 'afc')),
    ('Rede', 'label_bg_mode', 'Tipo de fundo atrás das palavras', 'choice', LABEL_BG_MODES, ('similitude', 'afc')),
    ('Rede', 'label_halo_width', 'Espessura do contorno das letras', 'float', (0.5, 12), ('similitude', 'afc')),
    ('Rede', 'label_bg_color', 'Cor do fundo das palavras', 'color_or_auto', None, ('similitude', 'afc')),
    ('Rede', 'label_bg_opacity', 'Opacidade do fundo das palavras (%)', 'int', (0, 100), ('similitude', 'afc')),
    ('Rede', 'edge_labels', 'Mostrar o índice nas arestas', 'bool', None, 'similitude'),
    ('Rede', 'edge_label_size', 'Tamanho do índice', 'int', (5, 30), 'similitude'),
    ('Comunidades', 'communities', 'Identificar comunidades (grupos de palavras ligadas)', 'bool', None, 'similitude'),
    ('Comunidades', 'halo', 'Halos coloridos das comunidades', 'bool', None, 'similitude'),
    ('Comunidades', 'halo_opacity', 'Opacidade dos halos (%)', 'int', (3, 100), 'similitude'),
    ('Comunidades', 'halo_pad', 'Folga dos halos', 'int', (4, 80), 'similitude'),
    ('Comunidades', 'legend', 'Legenda (comunidades, classes ou grupos)', 'bool', None, ('similitude', 'afc')),
    ('Cores', 'node_color_mode', 'Colorir nós', 'choice', ['Cor única', 'Por comunidade', 'Gradiente pela frequência'], 'similitude'),
    ('Cores', 'edge_color_mode', 'Colorir arestas', 'choice', ['Cor fixa', 'Cor da comunidade', 'Gradiente pela força'], 'similitude'),
    ('Cores', 'edge_color', 'Cor fixa das arestas', 'color', None, 'similitude'),
    ('Rótulos', 'label_min', 'Tamanho mínimo das palavras', 'int', (5, 60), ('similitude', 'dendrograma', 'afc')),
    ('Rótulos', 'label_max', 'Tamanho máximo das palavras', 'int', (5, 90), ('similitude', 'dendrograma', 'afc')),
    ('Rótulos', 'label_position', 'Posição das palavras', 'choice', ['À direita do nó', 'Centralizada', 'Acima do nó'], 'similitude'),
    ('Rótulos', 'label_color_mode', 'Cor das palavras', 'choice', ['Cor do texto', 'Cor da comunidade'], 'similitude'),
    ('Rótulos', 'label_bold_share', 'Negrito a partir de (% do maior)', 'int', (0, 101), ('similitude', 'dendrograma')),
    ('Rótulos', 'underscore', 'Compostos com espaço no lugar de _', 'bool', None, None),
    # Nuvem de palavras
    ('Forma', 'cloud_words', 'Quantas palavras mostrar', 'int', (5, 500), 'nuvem'),
    ('Forma', 'cloud_shape', 'Formato da nuvem', 'choice', ['Elipse', 'Retângulo', 'Círculo'], 'nuvem'),
    ('Forma', 'cloud_rotation', 'Palavras na vertical', 'choice', ['Nenhuma', 'Algumas (20%)', 'Muitas (40%)', 'Metade'], 'nuvem'),
    ('Forma', 'cloud_scale', 'Escala dos tamanhos', 'choice', ['Raiz quadrada', 'Linear', 'Logarítmica'], 'nuvem'),
    ('Forma', 'cloud_spacing', 'Espaço entre palavras', 'int', (0, 40), 'nuvem'),
    ('Rótulos', 'cloud_min', 'Tamanho da menor palavra', 'int', (5, 80), 'nuvem'),
    ('Rótulos', 'cloud_max', 'Tamanho da maior palavra', 'int', (10, 220), 'nuvem'),
    ('Rótulos', 'cloud_bold', 'Negrito nas mais frequentes', 'bool', None, 'nuvem'),
    ('Cores', 'cloud_color_mode', 'Colorir palavras', 'choice', ['Gradiente pela frequência', 'Paleta alternada', 'Por faixa de frequência', 'Cor única'], 'nuvem'),
    # Dendrograma (CHD)
    ('Forma', 'dendro_layout', 'Tipo de dendrograma', 'choice', DENDRO_LAYOUTS, 'dendrograma'),
    ('Forma', 'dendro_branch', 'Ramos da árvore', 'choice', ['Em ângulo reto', 'Diagonais (cladograma)', 'Curvos'], 'dendrograma'),
    ('Forma', 'dendro_pct_bars', 'Barrinha de preenchimento com o % de cada classe', 'bool', None, 'dendrograma'),
    ('Forma', 'dendro_bar_shape', 'Formato da barrinha', 'choice', BAR_SHAPES, 'dendrograma'),
    ('Forma', 'dendro_bar_outline', 'Contorno na barrinha', 'bool', None, 'dendrograma'),
    ('Cores', 'dendro_bar_outline_color', 'Cor do contorno da barrinha', 'choice', BAR_OUTLINE_COLORS, 'dendrograma'),
    ('Forma', 'dendro_bar_track', 'Fundo da parte vazia', 'choice', BAR_TRACKS, 'dendrograma'),
    ('Forma', 'dendro_bar_scale', 'Barrinha cheia quando', 'choice', BAR_SCALES, 'dendrograma'),
    ('Forma', 'dendro_bar_place', 'Lugar da barrinha', 'choice', BAR_PLACES, 'dendrograma'),
    ('Forma', 'dendro_bar_size', 'Espessura da barrinha', 'int', (4, 40), 'dendrograma'),
    ('Forma', 'dendro_words', 'Palavras por classe (0 = só a árvore)', 'int', (0, 80), 'dendrograma'),
    ('Forma', 'dendro_show_chi2', 'Escrever o χ² ao lado de cada palavra', 'bool', None, 'dendrograma'),
    ('Forma', 'dendro_boxes', 'Cabeçalho colorido das classes', 'bool', None, 'dendrograma'),
    ('Forma', 'dendro_line_width', 'Espessura das linhas da árvore', 'float', (0.5, 12), 'dendrograma'),
    ('Cores', 'dendro_line_color', 'Cor das linhas da árvore', 'color', None, 'dendrograma'),
    ('Cores', 'dendro_color_words', 'Palavras na cor da classe', 'bool', None, 'dendrograma'),
    # AFC
    ('Forma', 'afc_axes', 'Fatores no plano', 'choice', ['1 × 2', '1 × 3', '2 × 3'], 'afc'),
    ('Forma', 'afc_words', 'Palavras por classe/grupo (0 = só os grupos)', 'int', (0, 300), 'afc'),
    ('Forma', 'afc_points', 'Pontos na posição exata (com ligação até a palavra)', 'bool', None, 'afc'),
    ('Forma', 'afc_groups', 'Mostrar classes/modalidades no plano', 'bool', None, 'afc'),
    ('Rótulos', 'afc_group_names', 'Nome das classes/modalidades no plano', 'choice', AFC_NAMES, 'afc'),
    ('Rótulos', 'afc_name_chars', 'Letras no nome abreviado', 'int', (3, 80), 'afc'),
    ('Rótulos', 'afc_group_size', 'Tamanho do nome das classes/modalidades (0 = automático)', 'int', (0, 60), 'afc'),
    # Zipf
    ('Forma', 'nucleo_layout', 'Layout da órbita', 'choice', ['Raios', 'Órbitas (anéis de força)', 'Galáxia', 'Constelação', 'Bolhas', 'Pétalas'], 'nucleo'),
    ('Forma', 'nucleo_measure', 'Medida da força da associação', 'choice', ['Log-verossimilhança (G²)', 'χ²', 'Informação mútua (MI)', 'Delta P (direcional)'], 'nucleo'),
    ('Forma', 'nucleo_dark', 'Fundo de céu escuro na galáxia e na constelação', 'bool', None, 'nucleo'),
    ('Forma', 'nucleo_words', 'Palavras em volta do núcleo', 'int', (3, 150), 'nucleo'),
    ('Forma', 'nucleo_only_sig', 'Só associações significativas (p corrigido ≤ 0,05)', 'bool', None, 'nucleo'),
    ('Forma', 'nucleo_show_neg', 'Mostrar também repulsões (associação negativa)', 'bool', None, 'nucleo'),
    ('Forma', 'nucleo_distance', 'Distância ao núcleo conforme a força (mais forte, mais perto)', 'bool', None, 'nucleo'),
    ('Rótulos', 'nucleo_values', 'Escrever o χ² nas ligações', 'bool', None, 'nucleo'),
    ('Forma', 'zipf_line', 'Ligar os pontos (curva)', 'bool', None, 'zipf'),
    ('Forma', 'zipf_points', 'Mostrar os pontos', 'bool', None, 'zipf'),
]
# parâmetros comuns que também valem para o núcleo de associação
PARAMS = [(g, k, l, t, o, (tuple(kd) + ('nucleo',) if isinstance(kd, tuple) else (kd, 'nucleo'))) if k in ['declutter', 'edge_label_color', 'edge_max', 'edge_min', 'edge_opacity', 'label_bg', 'label_bg_color', 'label_bg_mode', 'label_bg_opacity', 'label_halo_width', 'label_max', 'label_min', 'spread'] and kd is not None else (g, k, l, t, o, kd)
          for g, k, l, t, o, kd in PARAMS]
GROUPS = ['Geral', 'Forma', 'Rede', 'Cores', 'Comunidades', 'Eixos e grade', 'Rótulos', 'Título e nota']

BASE = dict(
    canvas='Paisagem 10:7', background='#FFFFFF', font_family='Segoe UI', text_color='#1F2D3A',
    title_show=True, title_text='', title_size=24, title_bold=True, title_align='Esquerda', panel_letter='', panel_size=28,
    note_show=True, note_size=12, note_color='#5B6B78', palette='Marca GraphoriText', colors=None, underscore=False,
    freq_form='Barras horizontais', sort='Maior primeiro', bar_thickness=64, bar_radius=0, marker_size=8,
    color_mode='Cor única', highlight_n=3, muted_color='#C9D3DB', bar_outline='', bar_outline_width=0,
    axes='Esquerda e base (L)', axis_color='#1F2D3A', axis_width=1.5, ticks=True, tick_marks=True, grid=False, grid_color='#E3E8EC',
    grid_dash=False, value_title='Ocorrências', label_size=15, tick_size=12, value_labels='Fora da barra', value_size=12, label_rotation=45,
    node_shape='Círculos', node_min=4, node_max=13, node_outline='', node_outline_width=0, edge_style='Retas', edge_curvature=18,
    edge_direction='Alternada', label_bg_mode='Contorno justo nas letras', label_halo_width=2.5,
    afc_group_names='Código curto (1ª parte do nome)', afc_name_chars=16, afc_group_size=0, dendro_branch='Em ângulo reto', dendro_pct_bars=False, dendro_bar_shape='Arredondada (pílula)', dendro_bar_outline=True, dendro_bar_outline_color='Cor da classe',
    dendro_bar_track='Fundo claro da cor da classe', dendro_bar_scale='A classe tem 100% dos segmentos',
    dendro_bar_place='Logo abaixo do nome da classe', dendro_bar_size=12,
    edge_min=1, edge_max=7, edge_opacity=100, edge_labels=False, edge_label_size=10, communities=False, halo=False, halo_opacity=16,
    halo_pad=26, legend=False, node_color_mode='Cor única', edge_color_mode='Cor fixa', edge_color='#9AABB6',
    cloud_words=100, cloud_shape='Elipse', cloud_rotation='Algumas (20%)', cloud_scale='Raiz quadrada', cloud_spacing=4, cloud_min=11,
    cloud_max=72, cloud_bold=True, cloud_color_mode='Gradiente pela frequência', dendro_layout='Vertical (como o IRaMuTeQ)', dendro_words=15,
    dendro_show_chi2=False, dendro_boxes=True, dendro_line_width=2.0, dendro_line_color='#4B5B68', dendro_color_words=True,
    nucleo_layout='Raios', nucleo_measure='Log-verossimilhança (G²)', nucleo_dark=True, nucleo_words=30, nucleo_only_sig=False, nucleo_show_neg=False, nucleo_distance=True, nucleo_values=False, afc_axes='1 × 2', afc_words=20, afc_points=False, afc_groups=True, zipf_line=True, zipf_points=True, zipf_ticks=True,
    label_min=14, label_max=26, title_color='', label_color='', value_color='', tick_color='', legend_color='',
    edge_label_color='', label_bg=True, label_bg_color='', label_bg_opacity=100, declutter=True, spread=8, auto_fit=True, label_position='À direita do nó', label_color_mode='Cor do texto', label_bold_share=60,
)

DEFAULT_TEMPLATE = 'GraphoriText (padrão)'
OLD_TEMPLATES = {f'{LEGACY} (padrão)': DEFAULT_TEMPLATE}          # nomes gravados pelas versões até 0.9.0
OLD_PALETTES = {f'Marca {LEGACY}': 'Marca GraphoriText'}
_SANS = 'Arial'  # Helvetica/Arial: padrão das revistas Nature e Science
TEMPLATES = {
    'GraphoriText (padrão)': (None, 'Visual da marca GraphoriText: azul, rosa, amarelo e verde do logo; limpo, com título e nota do método.', {}),
    'Nature': (None, 'Inspirado nas figuras da Nature: Arial, letra de painel "a", sem título, eixos finos, paleta NPG.',
               dict(font_family=_SANS, title_show=False, panel_letter='a', note_show=False, palette='Nature (NPG)', text_color='#000000',
                    colors=['#3C5488', '#E64B35', '#00A087', '#4DBBD5', '#F39B7F', '#8491B4', '#91D1C2', '#DC0000', '#7E6148'],
                    axis_color='#000000', axis_width=1, label_size=14, tick_size=12, value_labels='Não mostrar', bar_thickness=70,
                    node_color_mode='Por comunidade', communities=True, node_outline='#FFFFFF', node_outline_width=1.2, edge_color='#B8B8B8',
                    edge_min=0.8, edge_max=4, label_min=12, label_max=22, label_bold_share=101, node_min=3, node_max=11)),
    'Science': (None, 'Inspirado na Science: Helvetica/Arial, título curto em negrito, paleta AAAS, colunas e grade discreta.',
                dict(font_family=_SANS, title_size=20, palette='Science (AAAS)', text_color='#111111', axis_color='#111111', axis_width=1.2,
                     freq_form='Colunas verticais', grid=True, grid_color='#E6E6E6', note_show=False, bar_thickness=72, label_rotation=40,
                     value_labels='Não mostrar', node_color_mode='Por comunidade', edge_color_mode='Cor da comunidade', communities=True,
                     edge_opacity=55, label_min=12, label_max=22)),
    'The Lancet': (None, 'Paleta The Lancet, barras arredondadas e valores ao lado, para artigos de saúde.',
                   dict(font_family=_SANS, palette='The Lancet', bar_radius=6, color_mode='Destacar as primeiras', highlight_n=3,
                        axes='Só o eixo das palavras', ticks=False, tick_marks=False, value_title='', node_color_mode='Por comunidade',
                        communities=True, halo=True, halo_opacity=12, edge_color='#ADB6B6')),
    'NEJM': (None, 'Paleta do New England Journal of Medicine; grade horizontal clara e eixo à esquerda.',
             dict(font_family='Georgia', palette='NEJM', title_bold=False, title_size=22, grid=True, grid_dash=True, axes='Só o eixo dos valores',
                  value_labels='Não mostrar', node_color_mode='Por comunidade', communities=True, edge_color='#C0C0C0', node_outline='#FFFFFF',
                  node_outline_width=1)),
    'Minimalista (Tufte)': (None, 'Só o essencial: sem eixos nem caixas, pontos ou arestas finas, valores escritos ao lado.',
                            dict(freq_form='Pontos (dot plot)', axes='Nenhum', ticks=False, grid=False, palette='Tons de cinza', marker_size=7,
                                 note_show=False, title_bold=False, title_size=20, node_shape='Só palavras', edge_min=0.6, edge_max=2.5,
                                 edge_color='#BBBBBB', edge_style='Curvas', label_position='Centralizada', label_min=12, label_max=30)),
    'Pirulito moderno': ('frequências', 'Gráfico de pirulito (linha + ponto) com cores vivas; leve e contemporâneo.',
                         dict(freq_form='Pirulito (lollipop)', palette='Tableau 10', color_mode='Uma cor por palavra', marker_size=10, axes='Nenhum',
                              grid=True, grid_dash=True, value_labels='Fora da barra', node_color_mode='Por comunidade', communities=True,
                              edge_style='Curvas', edge_color_mode='Cor da comunidade', edge_opacity=60, node_outline='#FFFFFF', node_outline_width=2)),
    'Colorido arredondado': ('frequências', 'Barras grossas com cantos arredondados, uma cor por palavra e valores dentro: bom para pôsteres.',
                             dict(palette='Pastel', color_mode='Uma cor por palavra', bar_radius=14, bar_thickness=80, axes='Nenhum', ticks=False,
                                  tick_marks=False, value_title='', value_labels='Dentro da barra', title_size=26, label_size=16)),
    'Rede orgânica (curvas)': ('similitude', 'Arestas curvas e coloridas pela comunidade, nós com contorno branco: visual fluido e contemporâneo.',
                               dict(edge_style='Curvas', edge_curvature=22, communities=True, node_color_mode='Por comunidade',
                                    edge_color_mode='Cor da comunidade', edge_opacity=65, palette='Tableau 10', node_outline='#FFFFFF',
                                    node_outline_width=2, edge_min=1.2, edge_max=6, label_bold_share=70)),
    'Gradiente Viridis': (None, 'Cores pela intensidade (Viridis: legível em P&B e para daltônicos).',
                          dict(palette='Viridis', color_mode='Gradiente pelo valor', bar_radius=3, node_color_mode='Gradiente pela frequência',
                               edge_color_mode='Gradiente pela força', edge_color='#7F8C8D', axes='Só o eixo das palavras', ticks=False, tick_marks=False,
                               value_title='')),
    'Halos de comunidades': ('similitude', 'Rede com grupos de palavras destacados por halos suaves (versão moderna do halo do IRaMuTeQ).',
                             dict(communities=True, halo=True, halo_opacity=20, node_color_mode='Por comunidade', edge_color_mode='Cor da comunidade',
                                  palette='Pastel', legend=True, edge_opacity=70, label_color_mode='Cor do texto', color_mode='Uma cor por palavra',
                                  bar_radius=8, axes='Nenhum', ticks=False, node_outline='#FFFFFF', node_outline_width=1.5)),
    'Apresentação (fundo escuro)': (None, 'Para slides: fundo escuro, cores neon, letras grandes, proporção 16:9.',
                                    dict(canvas='Larga 16:9 (slides)', background='#0F172A', text_color='#E2E8F0', note_color='#94A3B8',
                                         axis_color='#94A3B8', grid_color='#1E293B', palette='Neon (fundo escuro)', color_mode='Uma cor por palavra',
                                         bar_radius=10, label_size=17, title_size=28, edge_color='#475569', node_color_mode='Por comunidade',
                                         communities=True, edge_color_mode='Cor da comunidade', edge_opacity=50, label_min=15, label_max=30,
                                         grid=True, axes='Nenhum')),
    'Impressão P&B': (None, 'Preto, cinza e branco: sai igual em impressora sem cor.',
                      dict(palette='Tons de cinza', text_color='#000000', axis_color='#000000', bar_outline='#000000', bar_outline_width=1,
                           edge_color='#555555', node_outline='#000000', node_outline_width=1, colors=['#FFFFFF', '#000000', '#777777', '#BBBBBB'],
                           font_family='Times New Roman', title_bold=False)),
    'Acessível (Okabe–Ito)': (None, 'Cores distinguíveis por daltônicos e letras maiores.',
                              dict(palette='Alta distinção (Okabe–Ito)', label_size=18, tick_size=15, value_size=15, title_size=26,
                                   node_color_mode='Por comunidade', communities=True, label_min=16, label_max=30, legend=True,
                                   axis_width=2, edge_color='#8C8C8C')),
    'IRaMuTeQ clássico': (None, 'A “carinha antiga” do IRaMuTeQ/R: caixa, cinza, palavras com tamanho pela frequência e halos arco-íris.',
                          dict(font_family=_SANS, title_bold=True, title_align='Centro', title_size=18, axes='Caixa completa', palette='Tons de cinza',
                               colors=['#BEBEBE'], bar_outline='#000000', bar_outline_width=1, axis_color='#000000', text_color='#000000',
                               node_shape='Só palavras', edge_color='#000000', edge_min=0.8, edge_max=6, edge_labels=True, communities=True,
                               halo=True, halo_opacity=30, halo_pad=30, label_min=12, label_max=34, label_bold_share=101, note_show=False,
                               node_color_mode='Cor única')),
    'Galáxia': ('nucleo', 'Órbita lexical como uma galáxia: céu escuro com estrelas, núcleo brilhante e palavras em dois braços espirais.',
                dict(nucleo_layout='Galáxia', palette='Neon (fundo escuro)', label_min=12, label_max=26, edge_max=3, nucleo_words=36)),
    'Constelação': ('nucleo', 'Carta celeste: palavras como estrelas ligadas por linhas finas, sobre fundo noturno.',
                    dict(nucleo_layout='Constelação', label_min=11, label_max=22, edge_max=2.5, nucleo_words=30)),
    'Órbitas': ('nucleo', 'Três anéis de força em volta do núcleo, como um sistema solar: o anel interno reúne as associações mais fortes.',
                dict(nucleo_layout='Órbitas (anéis de força)', palette='Tableau 10', edge_opacity=55, nucleo_words=30)),
    'Bolhas': ('nucleo', 'Bolhas coloridas em volta do núcleo, com tamanho pela força da associação; visual leve e moderno.',
               dict(nucleo_layout='Bolhas', palette='Pastel', nucleo_words=28)),
    'Pétalas': ('nucleo', 'Ligações curvas e coloridas como pétalas de uma flor, saindo do núcleo.',
                dict(nucleo_layout='Pétalas', palette='Nature (NPG)', edge_max=5, nucleo_words=30)),
    'Barrinhas (pílula com contorno)': ('dendrograma', 'Dendrograma com uma barrinha arredondada em cada classe, que enche conforme o % '
                                        'de segmentos; contorno na cor da classe e fundo claro.',
                                        dict(dendro_pct_bars=True, dendro_bar_shape='Arredondada (pílula)', dendro_bar_outline=True,
                                             dendro_bar_track='Fundo claro da cor da classe', dendro_bar_size=14)),
    'Barrinhas na ponta (sem caixa)': ('dendrograma', 'A barrinha substitui a caixa colorida da classe e vira a ponta do dendrograma: '
                                       'os galhos chegam nela, e o nome e o % da classe ficam logo abaixo.',
                                       dict(dendro_pct_bars=True, dendro_bar_place='No lugar da caixa (a barrinha é a ponta)',
                                            dendro_bar_shape='Arredondada (pílula)', dendro_bar_outline=True,
                                            dendro_bar_track='Fundo claro da cor da classe', dendro_bar_size=22)),
    'Caixa-barrinha (reta, fundo escuro)': ('dendrograma', 'A própria caixa da classe vira a barrinha: a parte cheia na cor da classe, a vazia '
                                            'escura, e o nome e o % escritos dentro dela.',
                                            dict(dendro_pct_bars=True, dendro_bar_place='A caixa da classe vira a barrinha (nome dentro)',
                                                 dendro_bar_shape='Quadrada', dendro_bar_outline=False,
                                                 dendro_bar_track='Fundo escuro (mais contraste)')),
    'Caixa-barrinha (pílula com contorno)': ('dendrograma', 'A caixa da classe vira uma pílula com contorno escuro, cheia conforme o % da classe, '
                                             'com o nome e o % dentro.',
                                             dict(dendro_pct_bars=True, dendro_bar_place='A caixa da classe vira a barrinha (nome dentro)',
                                                  dendro_bar_shape='Arredondada (pílula)', dendro_bar_outline=True,
                                                  dendro_bar_outline_color='Cor das linhas da árvore', dendro_bar_track='Sem fundo')),
    'Barrinhas (quadradas, fundo escuro)': ('dendrograma', 'Barrinhas retas sem contorno, com a parte vazia escura para destacar a parte cheia.',
                                            dict(dendro_pct_bars=True, dendro_bar_shape='Quadrada', dendro_bar_outline=False,
                                                 dendro_bar_track='Fundo escuro (mais contraste)', dendro_bar_size=10)),
}
# Paleta escolhida pelo modelo vale para os gráficos de rede quando o modelo traz cores fixas só para barras.
_SIM_COLORS = {'IRaMuTeQ clássico': 'Arco-íris clássico (R)', 'Impressão P&B': 'Tons de cinza'}


# ---------------------------------------------------------------- estilos
def template_names(kind=None):
    return [n for n, (k, _, _) in TEMPLATES.items() if applies(k, kind)]


def template_name(name):
    """Nome atual de um modelo (gráficos e preferências das versões até 0.9.0 usam outro nome)."""
    return OLD_TEMPLATES.get(name, name)


def style_from_template(name, kind, user_templates=None):
    """Parâmetros completos de um modelo (pronto ou salvo pelo usuário)."""
    name = template_name(name)
    s = copy.deepcopy(BASE)
    if user_templates and name in user_templates:
        s.update(copy.deepcopy(user_templates[name].get('params', {})))
    else:
        s.update(copy.deepcopy(TEMPLATES.get(name, TEMPLATES[DEFAULT_TEMPLATE])[2]))
        if kind != 'frequências' and name in _SIM_COLORS:
            s['palette'] = _SIM_COLORS[name]; s['colors'] = None
    if not s.get('colors'):
        s['colors'] = list(G.PALETTES.get(s['palette'], G.PALETTES['Marca GraphoriText']))
    return s


def complete(style, kind='frequências'):
    s = copy.deepcopy(BASE); s.update(copy.deepcopy(style or {}))
    if not s.get('colors'):
        s['colors'] = list(G.PALETTES.get(s['palette'], G.PALETTES['Marca GraphoriText']))
    return s


def applies(target, kind):
    return target is None or kind == target or (isinstance(target, tuple) and kind in target)


def params_for(kind):
    return [p for p in PARAMS if applies(p[5], kind)]


# ------------------------------------------------------------- utilidades
def _hex(c):
    c = c.lstrip('#'); return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    """Cor entre a (t=0) e b (t=1)."""
    ra, ga, ba = _hex(a); rb, gb, bb = _hex(b)
    return '#%02X%02X%02X' % (round(ra + (rb - ra) * t), round(ga + (gb - ga) * t), round(ba + (bb - ba) * t))


def ramp(colors, t):
    t = min(1.0, max(0.0, t))
    if len(colors) == 1:
        return colors[0]
    pos = t * (len(colors) - 1); i = min(int(pos), len(colors) - 2)
    return mix(colors[i], colors[i + 1], pos - i)


def gradient(s):
    """Rampa de cores: a própria paleta se for sequencial; senão, de um tom claro até a primeira cor."""
    c = s['colors']
    if s['palette'] in SEQUENTIAL and len(c) > 2:
        return c
    bg = s['background'] or '#FFFFFF'
    return [mix(c[0], bg, 0.72), c[0]]


MEASURE = None  # função (texto, tamanho, negrito, fonte) -> largura; a interface instala a métrica real do Qt


def text_width(text, size, bold=False, family='Segoe UI'):
    if MEASURE:
        try:
            return MEASURE(text, size, bold, family)
        except Exception:
            pass
    return len(text) * size * (0.60 if bold else 0.55)


def nice_ticks(mx, n=5):
    if mx <= 0:
        return [0, 1]
    raw = mx / n; mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if raw <= m * mag)
    top = step * math.ceil(mx / step - 1e-9)
    return [round(i * step, 10) for i in range(int(round(top / step)) + 1)]


def fmt(v):
    if abs(v - round(v)) < 1e-9:
        return f'{int(round(v)):,}'.replace(',', '.')
    return f'{v:.2f}'.replace('.', ',')


def col(s, key):
    """Cor do parâmetro ``key`` ou, se automática (vazia), a cor do texto."""
    return s.get(key) or s['text_color']


def show(word, s):
    return word.replace('_', ' ') if s.get('underscore') else word


def _frame(s, title, note):
    """Fundo, título, letra do painel e nota; devolve (camadas, W, H, topo útil, base útil)."""
    W, H = CANVAS.get(s['canvas'], (1000, 700)); els = []; fam = s['font_family']; tc = s['text_color']
    if s['background']:
        els.append(G.element('rect', 'Fundo', geometry=[0, 0, W, H], x=0, y=0, color=s['background'], fill=s['background'], width=0,
                             role='background', locked=True))
    top = 24
    if s['panel_letter']:
        els.append(G.element('text', 'Letra do painel', text=s['panel_letter'], x=22, y=14, font=s['panel_size'], bold=True, family=fam,
                             color=col(s, 'title_color'), role='panel'))
        top = max(top, 14 + s['panel_size'] * 1.3)
    if s['title_show']:
        tx = s['title_text'] or title; center = s['title_align'] == 'Centro'
        x = W / 2 if center else (30 + (s['panel_size'] * 0.9 + 10 if s['panel_letter'] else 0))
        els.append(G.element('text', 'Título', text=tx, x=x, y=18, font=s['title_size'], bold=s['title_bold'], family=fam, color=col(s, 'title_color'),
                             role='title', anchor='middle' if center else 'start'))
        top = max(top, 18 + s['title_size'] * 1.45 + 10)
    bottom = H - 18
    if s['note_show'] and note:
        els.append(G.element('text', 'Nota do método', text=note, x=30, y=H - 14 - s['note_size'] * 1.3, font=s['note_size'],
                             family=fam, color=s['note_color'], role='note'))
        bottom = H - 22 - s['note_size'] * 1.5
    return els, W, H, top, bottom


def _bar_path(x, y, w, h, r, vertical):
    """Retângulo com a ponta (lado do valor) arredondada; coordenadas locais."""
    r = max(0.0, min(r, (w if vertical else h) / 2, (h if vertical else w)))
    if r <= 0:
        return f'M 0 0 L {w:.2f} 0 L {w:.2f} {h:.2f} L 0 {h:.2f} Z'
    if vertical:  # ponta em cima
        return (f'M 0 {h:.2f} L 0 {r:.2f} Q 0 0 {r:.2f} 0 L {w - r:.2f} 0 Q {w:.2f} 0 {w:.2f} {r:.2f} '
                f'L {w:.2f} {h:.2f} Z')
    return (f'M 0 0 L {w - r:.2f} 0 Q {w:.2f} 0 {w:.2f} {r:.2f} L {w:.2f} {h - r:.2f} Q {w:.2f} {h:.2f} {w - r:.2f} {h:.2f} '
            f'L 0 {h:.2f} Z')


# ------------------------------------------------------------ frequências
def frequency_chart(rows, top=12, style=None, title='Frequência das formas selecionadas'):
    s = complete(style, 'frequências'); fam = s['font_family']; tc = s['text_color']; cols = s['colors']
    sel = list(rows[:top])
    if s['sort'] == 'Menor primeiro':
        sel.sort(key=lambda r: (r['Frequência'], r['Palavra']))
    elif s['sort'] == 'Alfabética':
        sel.sort(key=lambda r: r['Palavra'])
    note = f'Até {top} formas • sem lematização • GraphoriText'
    els, W, H, y_top, y_bot = _frame(s, title, note)
    mx = max((r['Frequência'] for r in sel), default=1) or 1
    ticks = nice_ticks(mx); vmax = ticks[-1] or 1
    form = s['freq_form']; vertical = form == 'Colunas verticais'
    rank = {r['Palavra']: i for i, r in enumerate(sorted(sel, key=lambda r: -r['Frequência']))}
    ramp_c = gradient(s)

    def color_of(r, i):
        m = s['color_mode']
        if m == 'Gradiente pelo valor':
            return ramp(ramp_c, r['Frequência'] / mx)
        if m == 'Uma cor por palavra':
            return cols[i % len(cols)]
        if m == 'Destacar as primeiras':
            return cols[0] if rank[r['Palavra']] < s['highlight_n'] else s['muted_color']
        return cols[0]

    ls = s['label_size']; ts = s['tick_size']; vs = s['value_size']
    labels = [show(r['Palavra'], s) for r in sel]
    has_vtitle = bool(s['value_title'])
    axes = s['axes']
    show_cat_axis = axes in ('Esquerda e base (L)', 'Só o eixo das palavras', 'Caixa completa')
    show_val_axis = axes in ('Esquerda e base (L)', 'Só o eixo dos valores', 'Caixa completa')
    out_val = s['value_labels'] == 'Fora da barra'
    if not vertical:
        lab_w = max((text_width(t, ls, False, fam) for t in labels), default=40)
        x0 = 30 + min(lab_w, W * 0.38) + 14
        x1 = W - 40 - (max(text_width(fmt(r['Frequência']), vs, False, fam) for r in sel) + 10 if out_val and sel else 0)
        y0 = y_top + 6
        y1 = y_bot - (ts * 1.6 + 8 if s['ticks'] else 6) - (ls * 1.5 if has_vtitle else 0)
        n = max(1, len(sel)); slot = (y1 - y0) / n
        X = lambda v: x0 + (x1 - x0) * v / vmax
        # grade e eixos
        for t in ticks:
            if s['grid'] and t > 0:
                els.append(G.element('line', f'Grade {fmt(t)}', geometry=[X(t), y0, X(t), y1], color=s['grid_color'], width=1,
                                     dash=[4, 4] if s['grid_dash'] else None, role='grid'))
            if s['ticks']:
                els.append(G.element('text', f'Número do eixo {fmt(t)}', text=fmt(t), x=X(t), y=y1 + (7 if s['tick_marks'] else 4),
                                     font=ts, family=fam, color=col(s, 'tick_color'), anchor='middle', role='tick'))
            if s['tick_marks'] and show_val_axis:
                els.append(G.element('line', f'Marca {fmt(t)}', geometry=[X(t), y1, X(t), y1 + 5], color=s['axis_color'],
                                     width=s['axis_width'], role='axis'))
        if has_vtitle and (s['ticks'] or show_val_axis):
            els.append(G.element('text', 'Título do eixo', text=s['value_title'], x=(x0 + x1) / 2, y=y1 + ts * 1.6 + 12, font=ls,
                                 family=fam, color=col(s, 'tick_color'), anchor='middle', role='axis_title'))
        bar_h = slot * s['bar_thickness'] / 100
        for i, r in enumerate(sel):
            cy = y0 + slot * (i + 0.5); w = X(r['Frequência']) - x0; c = color_of(r, i); word = r['Palavra']
            if form in ('Barras horizontais',):
                els.append(G.element('path', 'Barra: ' + word, d=_bar_path(0, 0, w, bar_h, s['bar_radius'], False), x=x0, y=cy - bar_h / 2,
                                     color=s['bar_outline'] or c, fill=c, width=s['bar_outline_width'] if s['bar_outline'] else 0,
                                     role='bar', data_ref=word))
            elif form == 'Pirulito (lollipop)':
                els.append(G.element('line', 'Haste: ' + word, geometry=[x0, cy, x0 + w, cy], color=c, width=max(1.5, s['marker_size'] / 4),
                                     role='bar', data_ref=word))
            else:
                els.append(G.element('line', 'Guia: ' + word, geometry=[x0, cy, x1, cy], color=s['grid_color'], width=1, dash=[2, 4],
                                     role='grid', data_ref=word))
            if form in ('Pirulito (lollipop)', 'Pontos (dot plot)'):
                m = s['marker_size']
                els.append(G.element('ellipse', 'Ponto: ' + word, geometry=[-m, -m, 2 * m, 2 * m], x=x0 + w, y=cy, color=s['bar_outline'] or c,
                                     fill=c, width=s['bar_outline_width'] if s['bar_outline'] else 0, role='bar', data_ref=word))
            els.append(G.element('text', 'Rótulo: ' + word, text=labels[i], x=x0 - 10, y=cy, font=ls, family=fam, color=col(s, 'label_color'),
                                 anchor='end', vcenter=True, role='label', data_ref=word))
            if s['value_labels'] != 'Não mostrar':
                extra = s['marker_size'] if form in ('Pirulito (lollipop)', 'Pontos (dot plot)') else 0
                inside = s['value_labels'] == 'Dentro da barra' and form == 'Barras horizontais' and w > text_width(fmt(r['Frequência']), vs) + 12
                els.append(G.element('text', 'Valor: ' + word, text=fmt(r['Frequência']), x=x0 + w - 6 if inside else x0 + w + 6 + extra, y=cy,
                                     font=vs, family=fam, color=_contrast(c) if inside else col(s, 'value_color'), anchor='end' if inside else 'start',
                                     vcenter=True, role='value', data_ref=word))
        _axes_h(els, s, x0, x1, y0, y1, show_cat_axis, show_val_axis)
    else:
        rot = s['label_rotation']; lab_w = max((text_width(t, ls, False, fam) for t in labels), default=40)
        lab_h = (lab_w * math.sin(math.radians(rot)) + ls * math.cos(math.radians(rot))) if rot else ls * 1.4
        x0 = 30 + (ts * 0.6 * len(fmt(vmax)) + 12 if s['ticks'] else 6) + (ls * 1.6 if has_vtitle else 0)
        x1 = W - 30; y0 = y_top + (vs * 1.6 if out_val else 6); y1 = y_bot - min(lab_h, H * 0.4) - 14
        n = max(1, len(sel)); slot = (x1 - x0) / n
        Y = lambda v: y1 - (y1 - y0) * v / vmax
        for t in ticks:
            if s['grid'] and t > 0:
                els.append(G.element('line', f'Grade {fmt(t)}', geometry=[x0, Y(t), x1, Y(t)], color=s['grid_color'], width=1,
                                     dash=[4, 4] if s['grid_dash'] else None, role='grid'))
            if s['ticks']:
                els.append(G.element('text', f'Número do eixo {fmt(t)}', text=fmt(t), x=x0 - (9 if s['tick_marks'] else 6), y=Y(t), font=ts,
                                     family=fam, color=col(s, 'tick_color'), anchor='end', vcenter=True, role='tick'))
            if s['tick_marks'] and show_val_axis:
                els.append(G.element('line', f'Marca {fmt(t)}', geometry=[x0 - 5, Y(t), x0, Y(t)], color=s['axis_color'], width=s['axis_width'],
                                     role='axis'))
        if has_vtitle and (s['ticks'] or show_val_axis):
            els.append(G.element('text', 'Título do eixo', text=s['value_title'], x=30, y=(y0 + y1) / 2, font=ls, family=fam, color=col(s, 'tick_color'),
                                 anchor='middle', vcenter=True, angle=-90, role='axis_title'))
        bar_w = slot * s['bar_thickness'] / 100
        for i, r in enumerate(sel):
            cx = x0 + slot * (i + 0.5); h = y1 - Y(r['Frequência']); c = color_of(r, i); word = r['Palavra']
            els.append(G.element('path', 'Coluna: ' + word, d=_bar_path(0, 0, bar_w, h, s['bar_radius'], True), x=cx - bar_w / 2, y=y1 - h,
                                 color=s['bar_outline'] or c, fill=c, width=s['bar_outline_width'] if s['bar_outline'] else 0,
                                 role='bar', data_ref=word))
            els.append(G.element('text', 'Rótulo: ' + word, text=labels[i], x=cx, y=y1 + 8, font=ls, family=fam, color=col(s, 'label_color'),
                                 anchor='end' if rot else 'middle', angle=-rot, vcenter=bool(rot), role='label', data_ref=word))
            if s['value_labels'] != 'Não mostrar':
                inside = s['value_labels'] == 'Dentro da barra' and h > vs * 2
                els.append(G.element('text', 'Valor: ' + word, text=fmt(r['Frequência']), x=cx, y=(y1 - h + 4) if inside else (y1 - h - vs * 1.45),
                                     font=vs, family=fam, color=_contrast(c) if inside else col(s, 'value_color'), anchor='middle', role='value', data_ref=word))
        _axes_v(els, s, x0, x1, y0, y1, show_cat_axis, show_val_axis)
    return _finish(els)


def _finish(els):
    """Coordenadas com 2 casas (as mesmas que o editor guarda) e IDs únicos."""
    for e in els:
        e['x'] = round(float(e.get('x', 0)), 2); e['y'] = round(float(e.get('y', 0)), 2)
        if e.get('geometry'):
            e['geometry'] = [round(float(v), 2) for v in e['geometry']]
    return G.normalize(els)


def _contrast(c):
    r, g, b = _hex(c)
    return '#FFFFFF' if (0.299 * r + 0.587 * g + 0.114 * b) < 150 else '#111111'


def _axes_h(els, s, x0, x1, y0, y1, cat, val):
    a = dict(color=s['axis_color'], width=s['axis_width'], role='axis')
    if s['axes'] == 'Nenhum' or not s['axis_width']:
        return
    if cat:
        els.append(G.element('line', 'Eixo das palavras', geometry=[x0, y0, x0, y1], **a))
    if val:
        els.append(G.element('line', 'Eixo dos valores', geometry=[x0, y1, x1, y1], **a))
    if s['axes'] == 'Caixa completa':
        els.append(G.element('line', 'Caixa (topo)', geometry=[x0, y0, x1, y0], **a))
        els.append(G.element('line', 'Caixa (direita)', geometry=[x1, y0, x1, y1], **a))


def _axes_v(els, s, x0, x1, y0, y1, cat, val):
    a = dict(color=s['axis_color'], width=s['axis_width'], role='axis')
    if s['axes'] == 'Nenhum' or not s['axis_width']:
        return
    if cat:
        els.append(G.element('line', 'Eixo das palavras', geometry=[x0, y1, x1, y1], **a))
    if val:
        els.append(G.element('line', 'Eixo dos valores', geometry=[x0, y0, x0, y1], **a))
    if s['axes'] == 'Caixa completa':
        els.append(G.element('line', 'Caixa (topo)', geometry=[x0, y0, x1, y0], **a))
        els.append(G.element('line', 'Caixa (direita)', geometry=[x1, y0, x1, y1], **a))


# ------------------------------------------------------------- similitude
def communities(nodes, edges):
    """Comunidades por otimização de modularidade (Louvain, determinístico: ordem alfabética).

    ``edges``: (a, b, peso). Devolve {nó: número da comunidade}, numeradas da maior para a menor.
    É uma leitura descritiva da estrutura do grafo, não um teste estatístico.
    """
    graph = defaultdict(lambda: defaultdict(float))
    for a, b, w in edges:
        graph[a][b] += w; graph[b][a] += w
    for n in nodes:
        graph[n]
    members = {n: {n} for n in nodes}
    for _ in range(10):
        m2 = sum(sum(nb.values()) for nb in graph.values()) or 1.0
        k = {n: sum(nb.values()) for n, nb in graph.items()}
        comm = {n: n for n in graph}; tot = dict(k)
        moved_any = False
        for _round in range(30):
            moved = False
            for n in sorted(graph, key=str):
                c0 = comm[n]; tot[c0] -= k[n]
                links = defaultdict(float)
                for nb, w in graph[n].items():
                    if nb != n:
                        links[comm[nb]] += w
                best, gain_best = c0, links.get(c0, 0.0) - tot[c0] * k[n] / m2
                for c in sorted(links, key=str):
                    g = links[c] - tot[c] * k[n] / m2
                    if g > gain_best + 1e-12:
                        best, gain_best = c, g
                comm[n] = best; tot[best] = tot.get(best, 0.0) + k[n]
                if best != c0:
                    moved = moved_any = True
            if not moved:
                break
        if not moved_any:
            break
        new_members = defaultdict(set)
        for n, c in comm.items():
            new_members[c] |= members[n]
        new_graph = defaultdict(lambda: defaultdict(float))
        for a, nb in graph.items():
            for b, w in nb.items():
                new_graph[comm[a]][comm[b]] += w
        for c in new_members:
            new_graph[c]
        graph, members = new_graph, dict(new_members)
    groups = sorted(members.values(), key=lambda g: (-len(g), min(g)))
    return {n: i for i, g in enumerate(groups) for n in g}


def _hull(points):
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _halo_path(centers, pad, boxes=None):
    """Contorno suave em volta dos nós (e, se dadas, das caixas das palavras), com folga ``pad``."""
    pts = []
    for k, (x, y) in enumerate(centers):
        if boxes:
            x0, y0, x1, y1 = boxes[k]; g = pad * 0.45
            corners = [(x + x0, y + y0), (x + x1, y + y0), (x + x1, y + y1), (x + x0, y + y1)]
            pts += [(round(cx + g * math.cos(a), 2), round(cy + g * math.sin(a), 2)) for cx, cy in corners for a in (i * math.pi / 4 for i in range(8))]
        pts += [(round(x + pad * math.cos(a), 2), round(y + pad * math.sin(a), 2)) for a in (i * math.pi / 8 for i in range(16))]
    poly = _hull(pts)
    for _ in range(2):  # suavização de Chaikin
        nxt = []
        for i, p in enumerate(poly):
            q = poly[(i + 1) % len(poly)]
            nxt += [(0.75 * p[0] + 0.25 * q[0], 0.75 * p[1] + 0.25 * q[1]), (0.25 * p[0] + 0.75 * q[0], 0.25 * p[1] + 0.75 * q[1])]
        poly = nxt
    return 'M ' + ' L '.join(f'{x:.1f} {y:.1f}' for x, y in poly) + ' Z', poly


def _inside(poly, x, y):
    """Ponto dentro de polígono (paridade de cruzamentos)."""
    inside = False; n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1:
            inside = not inside
    return inside


def edge_shape(x1, y1, x2, y2, style, curvature, sign):
    """Caminho SVG de uma ligação e o ponto do meio (onde vai o índice). ``None`` = linha reta."""
    dx, dy = x2 - x1, y2 - y1; L = math.hypot(dx, dy) or 1.0; k = curvature / 100
    nx, ny = -dy / L * sign, dx / L * sign  # perpendicular unitária
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    if style == 'Curvas' and k:
        cx, cy = mx - dy * k * sign, my + dx * k * sign
        return f'M {x1:.2f} {y1:.2f} Q {cx:.2f} {cy:.2f} {x2:.2f} {y2:.2f}', ((mx + cx) / 2, (my + cy) / 2)
    if style == 'Arcos' and k:
        h = k * L * 0.5; o = h * 4 / 3  # controle a 4/3 da flecha: arco quase circular
        c1 = (x1 + nx * o + dx * 0.08, y1 + ny * o + dy * 0.08); c2 = (x2 + nx * o - dx * 0.08, y2 + ny * o - dy * 0.08)
        return (f'M {x1:.2f} {y1:.2f} C {c1[0]:.2f} {c1[1]:.2f} {c2[0]:.2f} {c2[1]:.2f} {x2:.2f} {y2:.2f}',
                ((x1 + 3 * c1[0] + 3 * c2[0] + x2) / 8, (y1 + 3 * c1[1] + 3 * c2[1] + y2) / 8))
    if style == 'Curvas em S' and k:
        h = k * L * 0.75
        c1 = (x1 + dx / 3 + nx * h, y1 + dy / 3 + ny * h); c2 = (x1 + 2 * dx / 3 - nx * h, y1 + 2 * dy / 3 - ny * h)
        return f'M {x1:.2f} {y1:.2f} C {c1[0]:.2f} {c1[1]:.2f} {c2[0]:.2f} {c2[1]:.2f} {x2:.2f} {y2:.2f}', (mx, my)
    if style in ('Cotovelo (ortogonal)', 'Cotovelo arredondado'):
        horiz = abs(dx) >= abs(dy)
        r = min(max(k, 0.05) * L * 0.5, abs(dx) / 2, abs(dy) / 2) if style == 'Cotovelo arredondado' else 0
        sx = 1 if dx >= 0 else -1; sy = 1 if dy >= 0 else -1
        if horiz:
            xm = mx
            if r:
                d = (f'M {x1:.2f} {y1:.2f} L {xm - sx * r:.2f} {y1:.2f} Q {xm:.2f} {y1:.2f} {xm:.2f} {y1 + sy * r:.2f} '
                     f'L {xm:.2f} {y2 - sy * r:.2f} Q {xm:.2f} {y2:.2f} {xm + sx * r:.2f} {y2:.2f} L {x2:.2f} {y2:.2f}')
            else:
                d = f'M {x1:.2f} {y1:.2f} L {xm:.2f} {y1:.2f} L {xm:.2f} {y2:.2f} L {x2:.2f} {y2:.2f}'
            return d, (xm, my)
        ym = my
        if r:
            d = (f'M {x1:.2f} {y1:.2f} L {x1:.2f} {ym - sy * r:.2f} Q {x1:.2f} {ym:.2f} {x1 + sx * r:.2f} {ym:.2f} '
                 f'L {x2 - sx * r:.2f} {ym:.2f} Q {x2:.2f} {ym:.2f} {x2:.2f} {ym + sy * r:.2f} L {x2:.2f} {y2:.2f}')
        else:
            d = f'M {x1:.2f} {y1:.2f} L {x1:.2f} {ym:.2f} L {x2:.2f} {ym:.2f} L {x2:.2f} {y2:.2f}'
        return d, (mx, ym)
    return None, (mx, my)


def edge_sign(direction, a, b, x1, y1, x2, y2, center):
    """Lado da curva: alternado pelo nome das palavras, fixo ou em relação ao centro da rede."""
    if direction == 'Sempre para um lado':
        return 1
    if direction == 'Sempre para o outro lado':
        return -1
    if direction in ('Para fora do centro', 'Para dentro do centro'):
        dx, dy = x2 - x1, y2 - y1; vx, vy = (x1 + x2) / 2 - center[0], (y1 + y2) / 2 - center[1]
        out = 1 if (-dy * vx + dx * vy) >= 0 else -1
        return out if direction == 'Para fora do centro' else -out
    return 1 if a < b else -1


def label_backing(s, name, text, font, bold, fam, kw, ref, under='#FFFFFF', pieces=()):
    """O que fica atrás de uma palavra para escondê-la das ligações.

    Devolve (camadas de fundo, campos extras do texto). No modo "Contorno justo nas letras" não há camada:
    o próprio texto ganha um contorno da cor do fundo (``halo``), que segue o desenho das letras e tapa o
    mínimo possível das ligações. ``under`` é a cor que está sob a palavra; ``pieces`` são (polígono, cor,
    opacidade) dos halos coloridos, recortados no fundo quando o modo usa retângulo/cápsula.
    """
    if not s.get('label_bg'):
        return [], {}
    op = s['label_bg_opacity'] / 100; color = s['label_bg_color'] or under
    mode = s.get('label_bg_mode') or LABEL_BG_MODES[0]
    if mode == LABEL_BG_MODES[0]:
        return [], dict(halo=round(float(s['label_halo_width']), 2), halo_color=color, halo_opacity=op)
    x0, y0, w, h = _text_rect(text, font, bold, fam, kw)
    if mode == LABEL_BG_MODES[1]:  # cápsula só da altura das letras
        cy = y0 + h / 2; h = font * 0.82; y0 = cy - h / 2 + font * 0.04; w -= 2; x0 += 1
        r = h / 2
    else:
        r = 0
    d = (f'M {r:.2f} 0 L {w - r:.2f} 0 Q {w:.2f} 0 {w:.2f} {r:.2f} L {w:.2f} {h - r:.2f} Q {w:.2f} {h:.2f} {w - r:.2f} {h:.2f} '
         f'L {r:.2f} {h:.2f} Q 0 {h:.2f} 0 {h - r:.2f} L 0 {r:.2f} Q 0 0 {r:.2f} 0 Z')
    base = s['label_bg_color'] or s['background'] or '#FFFFFF'
    out = [G.element('path', name, d=d, x=x0, y=y0, color=base, fill=base, width=0, opacity=op, role='label_bg', data_ref=ref)]
    if not s['label_bg_color']:
        for k, (poly, hc, hop) in enumerate(pieces):
            piece = _clip_rect(poly, x0 + 0.5, y0, x0 + w - 0.5, y0 + h)
            if len(piece) >= 3:
                dd = 'M ' + ' L '.join(f'{px - x0:.2f} {py - y0:.2f}' for px, py in piece) + ' Z'
                out.append(G.element('path', f'{name} (halo {k + 1})', d=dd, x=x0, y=y0, color=hc, fill=hc, width=0,
                                     opacity=op * hop, role='label_bg', data_ref=ref))
    return out, {}


def under_color(s, x, y, halo_polys):
    """Cor visível num ponto: o fundo misturado aos halos coloridos que o cobrem."""
    c = s['background'] or '#FFFFFF'
    for poly, hc in halo_polys:
        if _inside(poly, x, y):
            c = mix(c, hc, s['halo_opacity'] / 100)
    return c


def similitude_chart(result, positions, style=None, title=None):
    s = complete(style, 'similitude'); fam = s['font_family']; tc = s['text_color']; cols = s['colors']
    p = result['parameters']
    title = title or f"Similitude — {p.get('graph', 'árvore máxima')} de coocorrência"
    note = f"Segmentos de ~{p['size']} palavras • índice: {p['index']} • {p['graph']} • GraphoriText (método próprio)"
    els, W, H, y_top, y_bot = _frame(s, title, note)
    nodes = result['nodes']; edges = result['edges']
    if not nodes:
        return _finish(els)
    use_comm = s['communities'] or s['node_color_mode'] == 'Por comunidade' or s['edge_color_mode'] == 'Cor da comunidade' or s['halo'] or s['legend']
    comm = communities([n['Termo'] for n in nodes], [(e['Termo_A'], e['Termo_B'], float(e['Índice']) or 1e-9) for e in edges]) if use_comm else {}
    ncomm = (max(comm.values()) + 1) if comm else 0
    seg = {n['Termo']: n['Segmentos'] for n in nodes}; mx_n = max(seg.values()) or 1
    # área do desenho e reescala das posições do layout
    legend_w = 0
    if s['legend'] and comm:
        legend_w = min(300, 40 + max(text_width(_legend_text(g, comm, seg, s), 13) for g in range(min(ncomm, 10))))
    pad_l = 24 + s['node_max']; pad_r = 24 + s['node_max'] + (s['label_max'] * 3.2 if s['label_position'] == 'À direita do nó' else s['label_max'] * 2)
    pad_t = s['label_max'] * (1.6 if s['label_position'] == 'Acima do nó' else 0.9); pad_b = s['label_max'] * 0.9
    ax0, ax1 = 20 + pad_l, W - 20 - legend_w - pad_r; ay0, ay1 = y_top + pad_t + 4, y_bot - pad_b
    xs = [positions[t][0] for t in seg]; ys = [positions[t][1] for t in seg]
    bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
    sx = (ax1 - ax0) / ((bx1 - bx0) or 1); sy = (ay1 - ay0) / ((by1 - by0) or 1)
    pos = {t: (ax0 + (positions[t][0] - bx0) * sx if bx1 > bx0 else (ax0 + ax1) / 2,
               ay0 + (positions[t][1] - by0) * sy if by1 > by0 else (ay0 + ay1) / 2) for t in seg}
    share = {t: math.sqrt(seg[t] / mx_n) for t in seg}
    radius = {t: (s['node_min'] + (s['node_max'] - s['node_min']) * share[t]) if s['node_shape'] == 'Círculos' else 0 for t in seg}
    base_size = {t: s['label_min'] + (s['label_max'] - s['label_min']) * share[t] for t in seg}
    fsize = {t: round(base_size[t]) for t in seg}
    if s['declutter']:
        start = pos
        for factor in ((1.0, 0.9, 0.8, 0.7, 0.62, 0.55) if s['auto_fit'] else (1.0,)):
            fsize = {t: max(5, round(base_size[t] * factor)) for t in seg}
            boxes = {t: _label_box(show(t, s), fsize[t], radius[t], share[t] * 100 >= s['label_bold_share'],
                                   s['label_position'] if radius[t] > 0 else 'Centralizada', s['spread'], fam) for t in seg}
            pos, left = _declutter(start, boxes, (20, y_top, W - 20 - legend_w, y_bot))
            if not left:
                break
    ccol = lambda t: cols[comm[t] % len(cols)] if comm else cols[0]
    ramp_c = gradient(s)
    def halo_box(t):  # nó + palavra: o halo envolve a palavra inteira
        return _label_box(show(t, s), fsize[t], radius[t], share[t] * 100 >= s['label_bold_share'],
                          s['label_position'] if radius[t] > 0 else 'Centralizada', 0, fam)
    # halos
    halo_polys = []
    if s['halo'] and comm:
        for g in range(ncomm):
            mem = [t for t in seg if comm[t] == g]
            if len(mem) < 2:
                continue
            c = cols[g % len(cols)]
            d, poly = _halo_path([pos[t] for t in mem], s['halo_pad'], [halo_box(t) for t in mem]); halo_polys.append((poly, c))
            els.append(G.element('path', f'Halo da comunidade {g + 1}', d=d, x=0, y=0,
                                 color=c, fill=c, width=0, opacity=s['halo_opacity'] / 100, role='halo', data_ref=f'comunidade {g + 1}'))
    # arestas
    edge_texts = []

    def plates(name, text, font, bold, kw, ref):
        cx, cy = _text_center(text, font, bold, fam, kw)
        return label_backing(s, name, text, font, bold, fam, kw, ref, under_color(s, cx, cy, halo_polys),
                             [(poly, hc, s['halo_opacity'] / 100) for poly, hc in halo_polys])
    center = ((20 + W - 20 - legend_w) / 2, (y_top + y_bot) / 2)
    mx_w = max((float(e['Índice']) for e in edges), default=1) or 1
    for e in edges:
        a, b = e['Termo_A'], e['Termo_B']; (x1, y1), (x2, y2) = pos[a], pos[b]; f = float(e['Índice']) / mx_w
        width = round(s['edge_min'] + (s['edge_max'] - s['edge_min']) * f, 2)
        m = s['edge_color_mode']
        if m == 'Cor da comunidade' and comm:
            c = ccol(a) if comm[a] == comm[b] else s['edge_color']
        elif m == 'Gradiente pela força':
            c = ramp(ramp_c, 0.25 + 0.75 * f)
        else:
            c = s['edge_color']
        name = f'Aresta: {a} — {b}'; ref = f'{a}|{b}'; op = s['edge_opacity'] / 100
        sign = edge_sign(s['edge_direction'], a, b, x1, y1, x2, y2, center)
        d, (lx, ly) = edge_shape(x1, y1, x2, y2, s['edge_style'], s['edge_curvature'], sign)
        if d:
            els.append(G.element('path', name, d=d, x=0, y=0, color=c, fill='', width=width, opacity=op, role='edge', data_ref=ref))
        else:
            els.append(G.element('line', name, geometry=[x1, y1, x2, y2], width=width, color=c, opacity=op, role='edge', data_ref=ref))
        if s['edge_labels']:
            edge_texts.append((a, b, ref, fmt(float(e['Índice'])), lx, ly))
    # índices das arestas, depois de todas as arestas (nenhuma linha passa por cima deles)
    for a, b, ref, txt, lx, ly in edge_texts:
        fs = s['edge_label_size']; kw = dict(x=lx, y=ly, anchor='middle', vcenter=True)
        back, extra = plates(f'Fundo do índice: {a} — {b}', txt, fs, False, kw, ref); els += back
        els.append(G.element('text', f'Índice: {a} — {b}', text=txt, font=fs, family=fam,
                             color=col(s, 'edge_label_color'), role='edge_label', data_ref=ref, **kw, **extra))
    # nós e palavras: primeiro todos os nós, depois os fundos das palavras e por fim as palavras
    labels = []
    for n in sorted(nodes, key=lambda n: n['Segmentos']):
        t = n['Termo']; x, y = pos[t]; r = radius[t]; sh = share[t]
        m = s['node_color_mode']
        c = ccol(t) if m == 'Por comunidade' and comm else (ramp(ramp_c, 0.2 + 0.8 * sh) if m == 'Gradiente pela frequência' else cols[0])
        if r > 0:
            els.append(G.element('ellipse', 'Nó: ' + t, geometry=[-r, -r, 2 * r, 2 * r], x=x, y=y, color=s['node_outline'] or c, fill=c,
                                 width=s['node_outline_width'] if s['node_outline'] else 0, role='node', data_ref=t))
        font = fsize[t]
        lc = ccol(t) if s['label_color_mode'] == 'Cor da comunidade' and comm else (
            c if s['node_shape'] == 'Só palavras' and m != 'Cor única' else col(s, 'label_color'))
        bold = sh * 100 >= s['label_bold_share']
        pos_mode = s['label_position'] if r > 0 else 'Centralizada'
        if pos_mode == 'À direita do nó':
            kw = dict(x=x + r + 4, y=y, anchor='start', vcenter=True)
        elif pos_mode == 'Acima do nó':
            kw = dict(x=x, y=y - r - font * 1.3, anchor='middle', vcenter=False)
        else:
            kw = dict(x=x, y=y, anchor='middle', vcenter=True)
        labels.append((t, font, bold, lc, kw))
    extras = {}
    for t, font, bold, lc, kw in labels:
        back, extras[t] = plates('Fundo da palavra: ' + t, show(t, s), font, bold, kw, t); els += back
    for t, font, bold, lc, kw in labels:
        els.append(G.element('text', 'Rótulo: ' + t, text=show(t, s), font=font, bold=bold, family=fam, color=lc, role='label', data_ref=t,
                             **kw, **extras[t]))
    if s['legend'] and comm:
        lx = W - legend_w - 10; ly = y_top + 6
        els.append(G.element('text', 'Legenda: título', text='Comunidades', x=lx, y=ly, font=14, bold=True, family=fam, color=col(s, 'legend_color'), role='legend'))
        for g in range(min(ncomm, 10)):
            yy = ly + 30 + g * 24; c = cols[g % len(cols)]
            els.append(G.element('ellipse', f'Legenda: cor {g + 1}', geometry=[-6, -6, 12, 12], x=lx + 6, y=yy, color=c, fill=c, width=0, role='legend'))
            els.append(G.element('text', f'Legenda: comunidade {g + 1}', text=_legend_text(g, comm, seg, s), x=lx + 18, y=yy, font=13,
                                 family=fam, color=col(s, 'legend_color'), anchor='start', vcenter=True, role='legend'))
    return _finish(els)


def _text_rect(text, font, bold, family, kw):
    """Retângulo (x, y, largura, altura) ocupado por uma palavra posicionada com ``kw``."""
    w = text_width(text, font, bold, family) + 4; h = font * 1.18; a = kw['anchor']
    x0 = kw['x'] - (w - 2 if a == 'end' else (w / 2 if a == 'middle' else 2))
    y0 = kw['y'] - h / 2 if kw['vcenter'] else kw['y'] + font * 0.08
    return x0, y0, w, h


def _clip_rect(poly, x0, y0, x1, y1):
    """Recorte de polígono por retângulo (Sutherland–Hodgman)."""
    def clip(pts, inside, inter):
        out = []
        for i, cur in enumerate(pts):
            prev = pts[i - 1]
            if inside(cur):
                if not inside(prev):
                    out.append(inter(prev, cur))
                out.append(cur)
            elif inside(prev):
                out.append(inter(prev, cur))
        return out

    def ix(xv):
        return lambda p, q: (xv, p[1] + (q[1] - p[1]) * (xv - p[0]) / ((q[0] - p[0]) or 1e-12))

    def iy(yv):
        return lambda p, q: (p[0] + (q[0] - p[0]) * (yv - p[1]) / ((q[1] - p[1]) or 1e-12), yv)
    pts = list(poly)
    for inside, inter in ((lambda p: p[0] >= x0, ix(x0)), (lambda p: p[0] <= x1, ix(x1)),
                          (lambda p: p[1] >= y0, iy(y0)), (lambda p: p[1] <= y1, iy(y1))):
        if not pts:
            break
        pts = clip(pts, inside, inter)
    return pts


def _text_center(text, font, bold, family, kw):
    w = text_width(text, font, bold, family); a = kw['anchor']
    cx = kw['x'] + (w / 2 if a == 'start' else (-w / 2 if a == 'end' else 0))
    return cx, (kw['y'] if kw['vcenter'] else kw['y'] + font * 0.6)


def _plate(name, text, font, bold, family, x, y, anchor, vcenter, color, opacity, ref):
    """Fundo (retângulo arredondado) atrás de uma palavra: esconde as conexões que passam por baixo dela."""
    w = text_width(text, font, bold, family) + 4; h = font * 1.18
    x0 = x - (w if anchor == 'end' else (w / 2 if anchor == 'middle' else 0)) - (0 if anchor == 'middle' else (2 if anchor == 'start' else -2))
    y0 = y - h / 2 if vcenter else y + font * 0.08
    r = min(4.0, h / 2)
    d = (f'M {r:.2f} 0 L {w - r:.2f} 0 Q {w:.2f} 0 {w:.2f} {r:.2f} L {w:.2f} {h - r:.2f} Q {w:.2f} {h:.2f} {w - r:.2f} {h:.2f} '
         f'L {r:.2f} {h:.2f} Q 0 {h:.2f} 0 {h - r:.2f} L 0 {r:.2f} Q 0 0 {r:.2f} 0 Z')
    return G.element('path', name, d=d, x=x0, y=y0, color=color, fill=color, width=0, opacity=opacity / 100, role='label_bg', data_ref=ref)


def _label_box(text, font, r, bold, mode, spread, family='Segoe UI'):
    """Retângulo ocupado por nó + palavra, relativo ao centro do nó."""
    w = text_width(text, font, bold, family) * (1.02 if MEASURE else 1.1); h = font * 1.2; g = spread / 2
    if mode == 'À direita do nó':
        return (-r - g, -max(r, h / 2) - g, r + 4 + w + g, max(r, h / 2) + g)
    if mode == 'Acima do nó':
        return (-max(r, w / 2) - g, -r - font * 1.3 - g, max(r, w / 2) + g, r + g)
    return (-max(r, w / 2) - g, -max(r, h / 2) - g, max(r, w / 2) + g, max(r, h / 2) + g)


def _declutter(pos, boxes, area, iters=400):
    """Afasta nós cujas palavras se sobrepõem.

    A cada rodada, todas as sobreposições são medidas (varredura no eixo x) e cada par é separado pelo
    eixo de menor sobreposição; os deslocamentos são somados e aplicados juntos. Só a apresentação
    muda; ligações e números continuam os mesmos.
    """
    P = {t: [x, y] for t, (x, y) in pos.items()}; names = sorted(P)
    x0a, y0a, x1a, y1a = area

    def clamp(t):
        b = boxes[t]
        P[t][0] = min(max(P[t][0], x0a - b[0]), max(x0a - b[0], x1a - b[2]))
        P[t][1] = min(max(P[t][1], y0a - b[1]), max(y0a - b[1], y1a - b[3]))
    for t in names:
        clamp(t)
    for it in range(iters):
        R = {t: (P[t][0] + boxes[t][0], P[t][1] + boxes[t][1], P[t][0] + boxes[t][2], P[t][1] + boxes[t][3]) for t in names}
        order = sorted(names, key=lambda t: R[t][0]); D = {}
        for i, a in enumerate(order):
            ra = R[a]
            for b in order[i + 1:]:
                rb = R[b]
                if rb[0] >= ra[2]:
                    break
                ox = min(ra[2], rb[2]) - rb[0] if ra[0] <= rb[0] else min(ra[2], rb[2]) - ra[0]
                oy = min(ra[3], rb[3]) - max(ra[1], rb[1])
                if ox <= 0.5 or oy <= 0.5:  # tolerância de meio ponto
                    continue
                da = D.setdefault(a, [0.0, 0.0]); db = D.setdefault(b, [0.0, 0.0])
                # direção centro→centro, normalizada pelo tamanho das caixas (palavras são largas)
                sw = (ra[2] - ra[0]) + (rb[2] - rb[0]); sh = (ra[3] - ra[1]) + (rb[3] - rb[1])
                nx = ((rb[0] + rb[2]) - (ra[0] + ra[2])) / sw; ny = ((rb[1] + rb[3]) - (ra[1] + ra[3])) / sh
                L = math.hypot(nx, ny)
                if L < 1e-6:
                    nx, ny, L = 0.0, (1.0 if a < b else -1.0), 1.0
                px = nx / L * (ox / 2 + 0.6); py = ny / L * (oy / 2 + 0.6)
                if oy <= ox:  # privilegia o eixo de menor sobreposição sem anular o outro
                    px *= oy / ox
                else:
                    py *= ox / oy
                da[0] -= px; da[1] -= py; db[0] += px; db[1] += py
        if not D:
            break
        if it == iters - 1:
            return {t: (round(x, 2), round(y, 2)) for t, (x, y) in P.items()}, len(D)
        k = 0.6 if it < iters * 0.8 else 0.9
        for t, (dx, dy) in D.items():
            P[t][0] += dx * k; P[t][1] += dy * k; clamp(t)
    return {t: (round(x, 2), round(y, 2)) for t, (x, y) in P.items()}, 0


def _legend_text(g, comm, seg, s):
    top = sorted((t for t in seg if comm[t] == g), key=lambda t: (-seg[t], t))[:3]
    return f'{g + 1}. ' + ', '.join(show(t, s) for t in top)


def build(kind, analysis, style):
    """Gráfico de uma análise com o estilo dado (usado ao criar e ao trocar de modelo)."""
    import chart_more as M
    if kind == 'nuvem':
        return M.cloud_chart(analysis['rows'], style)
    if kind == 'dendrograma':
        return M.dendrogram_chart(analysis['result'], style)
    if kind == 'zipf':
        return M.zipf_chart(analysis['result'], style)
    if kind == 'nucleo':
        core = analysis['result']['core']
        return M.nucleus_chart(analysis['result'], style, 'Órbita lexical — ' + ', '.join(show(w, complete(style, kind)) for w in core[:4])
                               + ('…' if len(core) > 4 else ''))
    if kind == 'afc':
        res = analysis['result']
        if analysis.get('method_key') == 'especificidades':
            return M.afc_chart(res.get('afc'), style, f"Especificidades e AFC — {res['variable']}", group_key='Modalidade',
                               score_key='Especificidade', group_name=lambda g: g)
        return M.afc_chart(res.get('afc'), style, 'AFC da CHD (classes × formas)')
    if kind == 'similitude':
        return similitude_chart(analysis['result'], {k: tuple(v) for k, v in analysis['layout'].items()}, style)
    return frequency_chart(analysis['rows'], analysis['parameters']['top'], style)
