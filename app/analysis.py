"""Motores de análise do GraphoriText (método próprio, documentado).

Frequências
    Contagem de formas (minúsculas, NFC, sem lematização) e número de textos
    com cada forma, restrita aos termos selecionados para a execução.

Segmentação (unidade de análise da similitude)
    Cada texto é dividido em segmentos de ~``size`` palavras (padrão 40).
    Fronteiras preferidas: fim de frase (. ! ? ; :) ou quebra de linha. Frases
    curtas são reunidas até atingir o tamanho; frases com mais de 2×size
    palavras são cortadas em vírgulas e, se necessário, a cada ``size``
    palavras. Cada segmento recebe o identificador ``<ID do texto>#s<n>``,
    que vincula segmento, texto e linha.
    Esta regra é inspirada na prática do IRaMuTeQ (segmentos de ~40 formas
    ajustados à pontuação), mas NÃO reproduz seu algoritmo; não há
    equivalência declarada.

Similitude por coocorrência
    Entrada: termos selecionados (presença/ausência por segmento).
    Índice: coocorrência (nº de segmentos com os dois termos) ou Jaccard
    (coocorrência / segmentos com ao menos um dos termos).
    Grafo: árvore máxima (Kruskal; empates resolvidos pela ordem alfabética
    dos pares, deterministicamente) ou grafo com arestas acima de um limiar.
    Disposição gráfica (layout) é apenas apresentação e não altera os dados.

CHD (Reinert) e AFC não estão implementadas e permanecem desabilitadas.
"""
import math
import random
import re
import unicodedata
from collections import Counter
from itertools import combinations

from core import Cancelled, TOKEN_RE

SENT_RE = re.compile(r'(?<=[.!?;:])\s+|\n+')


def _chk(cancel, i):
    if cancel is not None and i % 25 == 0 and cancel():
        raise Cancelled('Análise cancelada. Nenhum resultado foi registrado.')


def frequencies(vocabulary, selected, minimum=1):
    return [{k: r[k] for k in ('Palavra', 'Frequência', 'Textos')} for r in vocabulary
            if selected.get(r['Palavra'], False) and r['Frequência'] >= minimum]


def segment_text(text, size=40):
    text = unicodedata.normalize('NFC', str(text))
    units = []
    for sentence in SENT_RE.split(text):
        if not sentence or not sentence.strip():
            continue
        toks = TOKEN_RE.findall(sentence.lower())
        if len(toks) > 2 * size:
            for part in re.split(r'(?<=,)\s+', sentence):
                pt = TOKEN_RE.findall(part.lower())
                units.extend(pt[i:i + size] for i in range(0, len(pt), size))
        elif toks:
            units.append(toks)
    segments = []; current = []
    for u in units:
        current.extend(u)
        if len(current) >= size:
            segments.append(current); current = []
    if current:
        if segments and len(current) < size // 4:
            segments[-1].extend(current)
        else:
            segments.append(current)
    return segments


def segment_corpus(rows, size=40, cancel=None):
    out = []
    for i, r in enumerate(rows):
        _chk(cancel, i)
        for n, seg in enumerate(segment_text(r.get('Texto', ''), size), 1):
            out.append(dict(Segmento=f"{r.get('ID', '')}#s{n:03d}", ID=r.get('ID', ''), Ordem=n, Palavras=len(seg), tokens=seg))
    return out


def maximum_spanning_tree(nodes, weighted_edges):
    """Kruskal. ``weighted_edges``: lista (a, b, peso). Determinístico."""
    parent = {n: n for n in nodes}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    tree = []
    for a, b, w in sorted(weighted_edges, key=lambda e: (-e[2], min(e[0], e[1]), max(e[0], e[1]))):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra; tree.append((a, b, w))
    return tree


def similitude(rows, terms, size=40, index='coocorrência', graph='árvore máxima', threshold=1, max_terms=150,
               progress=None, cancel=None):
    terms = list(dict.fromkeys(terms))
    segs = segment_corpus(rows, size, cancel)
    tset = set(terms)
    presence = Counter(); co = Counter()
    for i, s in enumerate(segs):
        _chk(cancel, i)
        present = sorted(tset.intersection(s['tokens']))
        presence.update(present)
        co.update(combinations(present, 2))
        if progress and i % 200 == 0:
            progress(int(80 * (i + 1) / max(1, len(segs))))
    nodes = [t for t in sorted(terms, key=lambda t: (-presence[t], t)) if presence[t] > 0][:max_terms]
    nset = set(nodes)
    edges = []
    for (a, b), n in co.items():
        if a in nset and b in nset and n > 0:
            if index == 'jaccard':
                w = n / (presence[a] + presence[b] - n)
            else:
                w = n
            edges.append((a, b, w))
    tree = set()
    if graph == 'árvore máxima':
        tree = {(min(a, b), max(a, b)) for a, b, _ in maximum_spanning_tree(nodes, edges)}
        kept = [e for e in edges if (min(e[0], e[1]), max(e[0], e[1])) in tree]
    else:
        kept = [e for e in edges if e[2] >= threshold]
    if progress:
        progress(100)
    node_rows = [dict(Termo=t, Segmentos=presence[t]) for t in nodes]
    edge_rows = [dict(Termo_A=min(a, b), Termo_B=max(a, b), Coocorrência=co[(min(a, b), max(a, b))],
                      Índice=round(w, 6), Grafo='sim') for a, b, w in sorted(kept, key=lambda e: (-e[2], min(e[0], e[1]), max(e[0], e[1])))]
    return dict(nodes=node_rows, edges=edge_rows, segments=len(segs),
                segment_table=[{k: s[k] for k in ('Segmento', 'ID', 'Ordem', 'Palavras')} for s in segs],
                parameters=dict(size=size, index=index, graph=graph, threshold=threshold, max_terms=max_terms))


def layout(nodes, edges, width=1000, height=700, iterations=300, seed=7):
    """Fruchterman–Reingold determinístico (semente fixa). Apenas apresentação."""
    n = len(nodes)
    if n == 0:
        return {}
    # Espaço livre (sem prender nós nas bordas, o que os amontoava) e leve gravidade ao
    # centro; no fim o desenho é reescalado para a área útil abaixo do título.
    rnd = random.Random(seed)
    pos = {v: [math.cos(2 * math.pi * i / n) * 300 + rnd.uniform(-5, 5), math.sin(2 * math.pi * i / n) * 300 + rnd.uniform(-5, 5)]
           for i, v in enumerate(nodes)}
    k = math.sqrt(1_000_000 / n)
    t = 120.0
    adj = [(e['Termo_A'], e['Termo_B']) for e in edges]
    for _ in range(iterations):
        disp = {v: [0.0, 0.0] for v in nodes}
        for a, b in combinations(nodes, 2):
            dx = pos[a][0] - pos[b][0]; dy = pos[a][1] - pos[b][1]
            d = max(0.01, math.hypot(dx, dy)); f = k * k / d
            disp[a][0] += dx / d * f; disp[a][1] += dy / d * f
            disp[b][0] -= dx / d * f; disp[b][1] -= dy / d * f
        for a, b in adj:
            dx = pos[a][0] - pos[b][0]; dy = pos[a][1] - pos[b][1]
            d = max(0.01, math.hypot(dx, dy)); f = d * d / k
            disp[a][0] -= dx / d * f; disp[a][1] -= dy / d * f
            disp[b][0] += dx / d * f; disp[b][1] += dy / d * f
        for v in nodes:
            disp[v][0] -= 0.02 * pos[v][0] * k / 10; disp[v][1] -= 0.02 * pos[v][1] * k / 10  # gravidade
            dx, dy = disp[v]; d = max(0.01, math.hypot(dx, dy))
            pos[v][0] += dx / d * min(d, t); pos[v][1] += dy / d * min(d, t)
        t = max(1.0, t * 0.98)
    xs = [p[0] for p in pos.values()]; ys = [p[1] for p in pos.values()]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    left, right, top, bottom = 50, width - 150, 80, height - 60  # margem à direita para os rótulos
    sx = (right - left) / max(1e-9, x1 - x0); sy = (bottom - top) / max(1e-9, y1 - y0)
    s = min(sx, sy)  # mesma escala nos dois eixos: não deforma o desenho
    ox = left + ((right - left) - (x1 - x0) * s) / 2; oy = top + ((bottom - top) - (y1 - y0) * s) / 2
    return {v: (round(ox + (p[0] - x0) * s, 2), round(oy + (p[1] - y0) * s, 2)) for v, p in pos.items()}


def similitude_with_layout(rows, terms, size=40, index='coocorrência', graph='árvore máxima', threshold=1, max_terms=150,
                           progress=None, cancel=None):
    res = similitude(rows, terms, size, index, graph, threshold, max_terms, progress, cancel)
    res['layout'] = layout([n['Termo'] for n in res['nodes']], res['edges'])
    return res
