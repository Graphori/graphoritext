"""Construtores dos gráficos das análises no estilo IRaMuTeQ: nuvem de palavras, dendrograma da CHD,
plano fatorial (AFC) e distribuição de Zipf. Usam os mesmos estilos e camadas editáveis de
``chart_styles``; trocar o estilo nunca altera os números da análise.
"""
import copy
import math
import re
import zlib

import graphics as G
from chart_styles import (complete, _frame, _finish, text_width, ramp, gradient, show, col, fmt, mix, _contrast,
                          _declutter, label_backing, AFC_NAMES)


def _rgn(s, W, y_top, y_bot, legend_w=0):
    return 24, y_top + 4, W - 24 - legend_w, y_bot


# --------------------------------------------------------------- nuvem
def cloud_chart(rows, style=None, title='Nuvem de palavras'):
    s = complete(style, 'nuvem'); fam = s['font_family']; cols = s['colors']
    words = [r for r in rows if r.get('Frequência', 0) > 0][:int(s['cloud_words'])]
    note = f"{len(words)} palavras mais frequentes entre as selecionadas • tamanho ∝ frequência • GraphoriText"
    els, W, H, y_top, y_bot = _frame(s, title, note)
    if not words:
        return _finish(els)
    x0, y0, x1, y1 = _rgn(s, W, y_top, y_bot)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; rw, rh = (x1 - x0) / 2, (y1 - y0) / 2
    if s['cloud_shape'] == 'Círculo':
        rw = rh = min(rw, rh)
    fmax = words[0]['Frequência']; fmin = words[-1]['Frequência']

    def share(f):
        if fmax == fmin:
            return 1.0
        if s['cloud_scale'] == 'Linear':
            return (f - fmin) / (fmax - fmin)
        if s['cloud_scale'] == 'Logarítmica':
            return (math.log(f) - math.log(fmin)) / (math.log(fmax) - math.log(fmin))
        return (math.sqrt(f) - math.sqrt(fmin)) / (math.sqrt(fmax) - math.sqrt(fmin))
    vertical_pct = {'Nenhuma': 0, 'Algumas (20%)': 20, 'Muitas (40%)': 40, 'Metade': 50}.get(s['cloud_rotation'], 0)
    ramp_c = gradient(s); n_bins = max(1, len(cols))
    placed = []; grid = {}; cell = 24; gap = s['cloud_spacing']

    def inside(bx0, by0, bx1, by1):
        if bx0 < x0 or bx1 > x1 or by0 < y0 or by1 > y1:
            return False
        if s['cloud_shape'] == 'Retângulo':
            return True
        return all(((px - cx) / rw) ** 2 + ((py - cy) / rh) ** 2 <= 1.0 for px, py in ((bx0, by0), (bx1, by0), (bx0, by1), (bx1, by1)))

    def free(b):
        for gx in range(int(b[0] // cell), int(b[2] // cell) + 1):
            for gy in range(int(b[1] // cell), int(b[3] // cell) + 1):
                for k in grid.get((gx, gy), ()):
                    o = placed[k]
                    if b[0] < o[2] and b[2] > o[0] and b[1] < o[3] and b[3] > o[1]:
                        return False
        return True

    def occupy(b):
        k = len(placed); placed.append(b)
        for gx in range(int(b[0] // cell), int(b[2] // cell) + 1):
            for gy in range(int(b[1] // cell), int(b[3] // cell) + 1):
                grid.setdefault((gx, gy), []).append(k)
    skipped = 0
    for i, r in enumerate(words):
        w = r['Palavra']; text = show(w, s); sh = share(r['Frequência'])
        size = s['cloud_min'] + (s['cloud_max'] - s['cloud_min']) * sh
        vert = i > 0 and (zlib.crc32(w.encode('utf-8')) % 100) < vertical_pct
        bold = s['cloud_bold'] and sh >= 0.5
        m = s['cloud_color_mode']
        if m == 'Gradiente pela frequência':
            c = ramp(ramp_c, 0.35 + 0.65 * sh)
        elif m == 'Paleta alternada':
            c = cols[i % len(cols)]
        elif m == 'Por faixa de frequência':
            c = cols[min(n_bins - 1, int((1 - sh) * n_bins))]
        else:
            c = cols[0]
        done = False
        for attempt in range(4):
            tw = text_width(text, size, bold, fam) + gap; th = size * 1.12 + gap
            bw, bh = (th, tw) if vert else (tw, th)
            ax, ay = (rw / max(rw, rh)), (rh / max(rw, rh))
            for step in range(9000):
                t = step * 0.07; rad = 1.6 * t
                px = cx + rad * math.cos(t) * ax; py = cy + rad * math.sin(t) * ay
                b = (px - bw / 2, py - bh / 2, px + bw / 2, py + bh / 2)
                if rad > max(rw, rh) * 1.05:
                    break
                if inside(*b) and free(b):
                    occupy(b)
                    els.append(G.element('text', 'Palavra: ' + w, text=text, x=px, y=py, font=round(size, 1), bold=bold, family=fam, color=c,
                                         anchor='middle', vcenter=True, angle=-90 if vert else 0, role='label', data_ref=w))
                    done = True; break
            if done:
                break
            size *= 0.8
        if not done:
            skipped += 1
    if skipped:
        for e in els:
            if e.get('role') == 'note':
                e['text'] += f' • {skipped} palavra(s) não couberam'
    return _finish(els)


# ---------------------------------------------------------- dendrograma
def _tree_drawer(els, lc, lw, branch, P, polar=False):
    """Desenha a árvore da CHD em coordenadas (u, v): u = posição da classe (x, y ou ângulo), v = profundidade.

    ``P(u, v)`` converte para a página. Ramos: em ângulo reto (como o IRaMuTeQ), diagonais (cladograma) ou curvos.
    """
    def seg(name, a, b):
        els.append(G.element('line', name, geometry=[*P(*a), *P(*b)], color=lc, width=lw, role='edge'))

    def arc(name, u0, u1, v):
        n = max(2, int(abs(u1 - u0) / 0.04)); pts = [P(u0 + (u1 - u0) * i / n, v) for i in range(n + 1)]
        els.append(G.element('path', name, d='M ' + ' L '.join(f'{x:.2f} {y:.2f}' for x, y in pts), x=0, y=0, color=lc, fill='',
                             width=lw, role='edge'))

    def link(name, parent, child):
        (u, v), (cu, cv) = parent, child
        if branch == 'Diagonais (cladograma)':
            seg(name, (u, v), (cu, cv))
        elif branch == 'Curvos':
            if polar:  # nos tipos circulares a curva acompanha o círculo: ângulo suavizado, raio crescente
                pts = []
                for i in range(25):
                    t = i / 24; e = t * t * (3 - 2 * t); pts.append(P(u + (cu - u) * e, v + (cv - v) * t))
                els.append(G.element('path', name, d='M ' + ' L '.join(f'{x:.2f} {y:.2f}' for x, y in pts), x=0, y=0, color=lc, fill='',
                                     width=lw, role='edge'))
                return
            mv = (v + cv) / 2; pts = [P(u, v), P(u, mv), P(cu, mv), P(cu, cv)]
            (x0, y0), (x1, y1), (x2, y2), (x3, y3) = pts
            els.append(G.element('path', name, d=f'M {x0:.2f} {y0:.2f} C {x1:.2f} {y1:.2f} {x2:.2f} {y2:.2f} {x3:.2f} {y3:.2f}', x=0, y=0,
                                 color=lc, fill='', width=lw, role='edge'))
        else:
            seg(name, (cu, v), (cu, cv))

    def draw(t, leaf_u, v_of, leaf_v):
        if 'classe' in t:
            return leaf_u[t['classe']], leaf_v(t)
        kids = [draw(c, leaf_u, v_of, leaf_v) for c in t['children']]; v = v_of(t)
        us = [k[0] for k in kids]; u = sum(us) / len(us)
        if branch == 'Em ângulo reto':
            if polar:
                arc(f"Árvore: divisão {t['order']}", min(us), max(us), v)
            else:
                seg(f"Árvore: divisão {t['order']}", (min(us), v), (max(us), v))
        for k in kids:
            link(f"Árvore: ramo {t['order']}", (u, v), k)
        t['_uv'] = (u, v)
        return u, v
    return draw


def _depths(tree, rank, levels, phylo):
    """Profundidade (0 = raiz, 1 = classes) de cada divisão: pela ordem das divisões ou, no filograma, pelo χ² acumulado."""
    if not phylo:
        return lambda t: rank[t['order']] / levels, lambda t: 1.0
    acc = {}

    def walk(t, d):
        if 'classe' in t:
            acc[('c', t['classe'])] = d; return d
        acc[t['order']] = d; step = max(float(t.get('chi2', 1.0) or 1.0), 1e-9)
        return max(walk(c, d + step) for c in t['children'])
    total = walk(tree, 0.0) or 1.0
    return (lambda t: acc[t['order']] / total), (lambda t: acc[('c', t['classe'])] / total)


def _word_rows(ws, s, mx_size, base):
    cmax = ws[0]['Chi2'] or 1
    return [(p, base + (mx_size - base) * math.sqrt(max(p['Chi2'], 0) / cmax)) for p in ws]


def dendrogram_chart(result, style=None, title='Classificação Hierárquica Descendente (CHD)'):
    s = complete(style, 'dendrograma'); cols = s['colors']
    st = result['stats']; classes = {c['Classe']: c for c in result['classes']}
    layout = s['dendro_layout']
    note = (f"{st['classificados']} de {st['segmentos_ativos']} segmentos classificados ({fmt(st['percentual_classificado'])}%) • "
            f"{st['formas_ativas']} formas ativas • método de Reinert" +
            (' • comprimento dos galhos ∝ χ² de cada divisão' if layout.startswith('Filograma') else '') + ' • GraphoriText')
    els, W, H, y_top, y_bot = _frame(s, title, note)
    color = {k: cols[(k - 1) % len(cols)] for k in classes}
    words = {k: [p for p in result['profiles'] if p['Classe'] == k and p['Chi2'] > 0][:int(s['dendro_words'])] for k in classes}
    orders = []

    def collect(t):
        if 'children' in t:
            orders.append(t['order'])
            for c in t['children']:
                collect(c)
    tree = copy.deepcopy(result['tree']); collect(tree)
    rank = {o: i for i, o in enumerate(sorted(orders))}; levels = max(1, len(orders))
    wcolor = lambda k: color[k] if s['dendro_color_words'] else col(s, 'label_color')
    wtext = lambda p, sep='  ': show(p['Forma'], s) + (f"{sep}{fmt(round(p['Chi2'], 1))}" if s['dendro_show_chi2'] else '')
    pct_max = max((c['Percentual'] for c in classes.values()), default=1) or 1
    if layout == 'Horizontal':
        _dendro_horizontal(els, s, tree, classes, words, color, W, y_top, y_bot, rank, levels, wcolor, wtext, pct_max)
    elif layout in ('Circular (leque)', 'Radial (sol)'):
        _dendro_polar(els, s, tree, classes, words, color, W, y_top, y_bot, rank, levels, wcolor, wtext, layout == 'Radial (sol)')
    else:
        _dendro_vertical(els, s, tree, classes, words, color, W, y_top, y_bot, rank, levels, wcolor, wtext, pct_max, layout)
    return _finish(els)


def round_rect_d(w, h, r):
    """Retângulo de cantos arredondados (coordenadas locais, origem no canto superior esquerdo)."""
    r = max(0.0, min(r, w / 2, h / 2))
    if r <= 0.01:
        return f'M 0 0 L {w:.2f} 0 L {w:.2f} {h:.2f} L 0 {h:.2f} Z'
    k = r * 0.5523
    return (f'M {r:.2f} 0 L {w - r:.2f} 0 C {w - r + k:.2f} 0 {w:.2f} {r - k:.2f} {w:.2f} {r:.2f} L {w:.2f} {h - r:.2f} '
            f'C {w:.2f} {h - r + k:.2f} {w - r + k:.2f} {h:.2f} {w - r:.2f} {h:.2f} L {r:.2f} {h:.2f} '
            f'C {r - k:.2f} {h:.2f} 0 {h - r + k:.2f} 0 {h - r:.2f} L 0 {r:.2f} C 0 {r - k:.2f} {r - k:.2f} 0 {r:.2f} 0 Z')


def pct_gauge(els, s, k, c, pct, pct_max, x, y, w, bg=None, h=None, info=None):
    """Barrinha deitada que enche conforme o % de segmentos da classe (como um medidor).
    x, y = canto superior esquerdo. Devolve a altura ocupada."""
    h = float(h or s['dendro_bar_size']); bg = bg or s['background'] or '#FFFFFF'
    shape = s['dendro_bar_shape']; r = h / 2 if shape.startswith('Arredondada') else (min(4.0, h * 0.3) if shape == 'Cantos suaves' else 0)
    frac = max(0.0, min(1.0, pct / (pct_max if s['dendro_bar_scale'] == 'A classe é a maior' else 100.0)))
    track = s['dendro_bar_track']; outline = s['dendro_bar_outline']
    tc = {'Fundo claro da cor da classe': mix(c, bg, 0.8), 'Fundo cinza': mix('#9CA3AF', bg, 0.55),
          'Fundo escuro (mais contraste)': mix(c, '#000000', 0.62)}.get(track)
    ow = min(3.5, max(1.0, h * 0.12)) if outline else 0
    oc = s['dendro_line_color'] if s['dendro_bar_outline_color'] == 'Cor das linhas da árvore' else c
    if tc or outline:
        els.append(G.element('path', f'Classe {k}: barrinha (parte vazia)', d=round_rect_d(w, h, r), x=x, y=y, color=oc if outline else (tc or c),
                             fill=tc or '', width=ow, role='pct_bar', data_ref=f'classe {k}'))
    pad = ow + min(4.0, max(1.0, h * 0.14)) if outline else 0
    iw, ih = (w - 2 * pad) * frac, h - 2 * pad
    if info is not None:
        info.update(pad=pad, iw=max(0.0, iw), track=tc)
    if iw > 0.3 and ih > 0.3:
        ir = max(0.0, r - pad) if r else 0
        els.append(G.element('path', f'Classe {k}: barrinha (parte cheia)', d=round_rect_d(iw, ih, min(ir, iw / 2) if ir else 0), x=x + pad, y=y + pad,
                             color=c, fill=c, width=0, role='pct_bar', data_ref=f'classe {k}'))
    return h


def _bar_tip(s):
    return s['dendro_pct_bars'] and s['dendro_bar_place'].startswith('No lugar da caixa')


def _bar_box(s):
    return s['dendro_pct_bars'] and s['dendro_bar_place'].startswith('A caixa da classe vira')


def gauge_box(els, s, k, c, pct, pct_max, x, y, w, h, hn, hp, fam):
    """A caixa da classe vira a barrinha: medidor da altura da caixa, com o nome e o % escritos dentro.
    O texto fica sobre a parte cheia quando cabe nela; senão, sobre a parte vazia."""
    inf = {}; pct_gauge(els, s, k, c, pct, pct_max, x, y, w, h=h, info=inf)
    pad, iw = inf['pad'], inf['iw']; tw = max(text_width(f'Classe {k}', hn, True, fam), text_width(f'{fmt(pct)}%', hp, False, fam))
    if tw + 12 <= iw:
        cx, tc = x + pad + iw / 2, _contrast(c)
    else:
        x0 = x + pad + iw; x1 = x + w - pad; cx = (x0 + x1) / 2 if x1 - x0 >= tw + 8 else x + w / 2
        tc = _contrast(inf['track']) if inf['track'] else c
    cy = y + h / 2; gap = (hn + hp) * 0.36
    els.append(G.element('text', f'Classe {k}: nome', text=f'Classe {k}', x=cx, y=cy - gap, font=round(hn, 1), bold=True, family=fam,
                         color=tc, anchor='middle', vcenter=True, role='class_label', data_ref=f'classe {k}'))
    els.append(G.element('text', f'Classe {k}: percentual', text=f'{fmt(pct)}%', x=cx, y=cy + gap, font=round(hp, 1), family=fam,
                         color=tc, anchor='middle', vcenter=True, role='class_label', data_ref=f'classe {k}'))


def _class_header(els, s, k, c, pct, x, y, w, head_h, hn, hp, fam, pct_max):
    """Cabeçalho da classe (caixa colorida, nome e %) e, se pedido, a barrinha do percentual logo abaixo.
    No lugar “a barrinha é a ponta”, a barrinha substitui a caixa e o nome e o % ficam embaixo dela."""
    if _bar_box(s):
        gauge_box(els, s, k, c, pct, pct_max, x - w / 2, y, w, head_h, hn, hp, fam); return 0
    if _bar_tip(s):
        bw = w - 4; bh = pct_gauge(els, s, k, c, pct, pct_max, x - bw / 2, y - 6, bw); ty = y - 6 + bh + 5
        els.append(G.element('text', f'Classe {k}: nome', text=f'Classe {k}', x=x, y=ty, font=round(hn, 1), bold=True,
                             family=fam, color=c, anchor='middle', role='class_label', data_ref=f'classe {k}'))
        els.append(G.element('text', f'Classe {k}: percentual', text=f'{fmt(pct)}%', x=x, y=ty + hn * 1.35, font=round(hp, 1),
                             family=fam, color=c, anchor='middle', role='class_label', data_ref=f'classe {k}'))
        return (bh - 1 + hn * 1.35 + hp * 1.3) - head_h
    if s['dendro_boxes']:
        els.append(G.element('rect', f'Classe {k}: caixa', geometry=[-w / 2, 0, w, head_h], x=x, y=y, color=c, fill=c, width=0,
                             role='class_box', data_ref=f'classe {k}'))
        tc = _contrast(c)
    else:
        tc = c
    els.append(G.element('text', f'Classe {k}: nome', text=f'Classe {k}', x=x, y=y + 5, font=round(hn, 1), bold=True,
                         family=fam, color=tc, anchor='middle', role='class_label', data_ref=f'classe {k}'))
    els.append(G.element('text', f'Classe {k}: percentual', text=f'{fmt(pct)}%', x=x, y=y + 5 + hn * 1.35, font=round(hp, 1),
                         family=fam, color=tc, anchor='middle', role='class_label', data_ref=f'classe {k}'))
    if s['dendro_pct_bars'] and not _bar_at_foot(s):
        bw = w - 8
        return pct_gauge(els, s, k, c, pct, pct_max, x - bw / 2, y + head_h + 6, bw) + 8
    return 0


def _bar_at_foot(s):
    return s['dendro_pct_bars'] and s['dendro_bar_place'] == 'No fim da lista de palavras'


def _dendro_vertical(els, s, tree, classes, words, color, W, y_top, y_bot, rank, levels, wcolor, wtext, pct_max, layout):
    fam = s['font_family']; K = len(classes); lw = s['dendro_line_width']; lc = s['dendro_line_color']
    phylo = layout.startswith('Filograma')
    x0, x1 = 30, W - 30; slot = (x1 - x0) / K
    tree_top = y_top + 10 + (14 if phylo else 0)
    tree_h = (y_bot - y_top) * (0.26 if s['dendro_words'] else 0.62)
    leaf_y = tree_top + tree_h
    leaf_u = {k: x0 + slot * (k - 0.5) for k in classes}
    v_node, v_leaf = _depths(tree, rank, levels, phylo)
    P = lambda u, v: (u, tree_top + tree_h * v)
    draw = _tree_drawer(els, lc, lw, s['dendro_branch'], P)
    rx, rv = draw(tree, leaf_u, v_node, v_leaf)
    rx, ry = P(rx, rv)
    els.append(G.element('line', 'Árvore: raiz', geometry=[rx, ry - 14, rx, ry], color=lc, width=lw, role='edge'))
    if phylo:  # classes que terminam antes da linha das classes: linha pontilhada até o cabeçalho
        def dots(t):
            if 'classe' in t:
                return
            for c in t['children']:
                if 'classe' in c:
                    yy = P(0, v_leaf(c))[1]
                    if yy < leaf_y - 1:
                        els.append(G.element('line', f"Árvore: prolongamento da classe {c['classe']}", geometry=[leaf_u[c['classe']], yy, leaf_u[c['classe']], leaf_y],
                                             color=lc, width=max(0.6, lw * 0.5), dash=[3, 4], role='edge'))
                else:
                    dots(c)
        dots(tree)

        def chi_labels(t):
            if 'classe' in t:
                return
            u, v = t['_uv']; x, y = P(u, v)
            els.append(G.element('text', f"χ² da divisão {t['order']}", text=f"χ² {fmt(round(float(t.get('chi2', 0)), 1))}", x=x + 4, y=y - 3,
                                 font=max(8, round(s['label_min'] * 0.7, 1)), family=fam, color=col(s, 'label_color'), anchor='start',
                                 role='tick', halo=2, halo_color=s['background'] or '#FFFFFF'))
            for c in t['children']:
                chi_labels(c)
        chi_labels(tree)
    hn = max(11, s['label_max'] * 0.62); hp = max(10, s['label_max'] * 0.55); head_h = hn * 1.35 + hp * 1.3 + 10
    extra = 0
    for k in classes:
        extra = _class_header(els, s, k, color[k], classes[k]['Percentual'], leaf_u[k], leaf_y + 6, slot - 8, head_h, hn, hp, fam, pct_max)
    list_top = leaf_y + 6 + head_h + extra + 10; avail = y_bot - list_top
    foot = _bar_at_foot(s)
    if foot:
        bh = s['dendro_bar_size']; avail -= bh + 12
    for k in classes:
        ws = words[k]
        if not ws:
            continue
        xl = leaf_u[k] - slot / 2
        if layout == 'Colunas com barras de χ²':
            _column_bars(els, s, k, ws, xl, slot, list_top, avail, color[k], wcolor(k), fam)
        elif layout == 'Nuvens por classe':
            _class_cloud(els, s, k, ws, xl, slot, list_top, avail, wcolor(k), wtext, fam)
        else:
            sizes = _word_rows(ws, s, s['label_max'], s['label_min'])
            need = sum(z * 1.22 for _, z in sizes); f = min(1.0, avail / need) if need else 1.0
            y = list_top
            for p, z in sizes:
                z *= f; text = wtext(p); strong = p is ws[0] and s['label_bold_share'] <= 100
                tw = text_width(text, z, strong, fam)
                if tw > slot - 6:
                    z *= (slot - 6) / tw
                els.append(G.element('text', f"Classe {k}: {p['Forma']}", text=text, x=leaf_u[k], y=y, font=round(z, 1), family=fam,
                                     color=wcolor(k), anchor='middle', bold=strong, role='label', data_ref=p['Forma']))
                y += z * 1.22
    if foot:  # barrinha logo depois da última palavra de cada coluna
        for k in classes:
            ends = [e['y'] + e['font'] * (0.6 if e.get('vcenter') else 1.25) for e in els
                    if e.get('role') == 'label' and e['name'].startswith(f'Classe {k}: ')]
            bw = slot - 16; yb = min(max(ends, default=list_top) + 8, y_bot - bh - 2)
            pct_gauge(els, s, k, color[k], classes[k]['Percentual'], pct_max, leaf_u[k] - bw / 2, yb, bw)


def _column_bars(els, s, k, ws, xl, slot, top, avail, c, wc, fam):
    """Coluna da classe: palavra à esquerda e barra proporcional ao χ² à direita."""
    n = len(ws); row = min(s['label_max'] * 1.3, avail / max(1, n)); z = max(5, row / 1.3)
    cmax = ws[0]['Chi2'] or 1; xm = xl + slot * 0.52; bmax = slot * 0.44 - 4
    for i, p in enumerate(ws):
        text = show(p['Forma'], s); zz = z; tw = text_width(text, zz, False, fam)
        if tw > slot * 0.5 - 6:
            zz *= (slot * 0.5 - 6) / tw
        y = top + i * row + row / 2
        els.append(G.element('text', f"Classe {k}: {p['Forma']}", text=text, x=xm - 4, y=y, font=round(zz, 1), family=fam, color=wc,
                             anchor='end', vcenter=True, role='label', data_ref=p['Forma']))
        bw = max(1.5, bmax * p['Chi2'] / cmax); bh = max(3, row * 0.62)
        els.append(G.element('rect', f"Classe {k}: barra de {p['Forma']}", geometry=[0, -bh / 2, bw, bh], x=xm, y=y, color=c, fill=c, width=0,
                             role='bar', data_ref=p['Forma']))
        if s['dendro_show_chi2']:
            els.append(G.element('text', f"Classe {k}: χ² de {p['Forma']}", text=fmt(round(p['Chi2'], 1)), x=xm + bw + 3, y=y,
                                 font=round(max(5, zz * 0.75), 1), family=fam, color=col(s, 'label_color'), anchor='start', vcenter=True, role='value',
                                 data_ref=p['Forma']))


def _class_cloud(els, s, k, ws, xl, slot, top, avail, wc, wtext, fam):
    """Pequena nuvem por classe: tamanho ∝ χ², linhas centralizadas com as palavras mais fortes no meio."""
    sizes = _word_rows(ws, s, s['label_max'] * 1.35, s['label_min'] * 0.85); width = slot - 10
    for scale in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.42, 0.35):
        lines = []; cur = []; xw = 0
        for p, z in sizes:
            z *= scale; text = show(p['Forma'], s); tw = text_width(text, z, False, fam) + z * 0.45
            if tw > width:
                z *= width / tw; tw = width
            if cur and xw + tw > width:
                lines.append((cur, xw)); cur = []; xw = 0
            cur.append((p, z, text, tw)); xw += tw
        if cur:
            lines.append((cur, xw))
        height = sum(max(z for _, z, _, _ in ln) * 1.15 for ln, _ in lines)
        if height <= avail:
            break
    # a linha com as palavras mais fortes fica no meio
    order = []
    for i, ln in enumerate(lines):
        if i % 2:
            order.insert(0, ln)
        else:
            order.append(ln)
    yy = top + max(0, (min(avail, height * 1.6) - height) / 2)
    for ln, xw in order:
        lh = max(z for _, z, _, _ in ln) * 1.15; x = xl + 5 + (width - xw) / 2
        for p, z, text, tw in ln:
            els.append(G.element('text', f"Classe {k}: {p['Forma']}", text=text, x=x + tw / 2, y=yy + lh / 2, font=round(z, 1), family=fam,
                                 color=wc, anchor='middle', vcenter=True, bold=p is ws[0] and s['label_bold_share'] <= 100,
                                 role='label', data_ref=p['Forma']))
            x += tw
        yy += lh


def _dendro_horizontal(els, s, tree, classes, words, color, W, y_top, y_bot, rank, levels, wcolor, wtext, pct_max):
    fam = s['font_family']; K = len(classes); lw = s['dendro_line_width']; lc = s['dendro_line_color']
    band = (y_bot - y_top - 6) / K; tree_x0 = 30; tree_w = min(260, W * 0.22); leaf_xx = tree_x0 + tree_w
    leaf_u = {k: y_top + 6 + band * (k - 0.5) for k in classes}
    v_node, v_leaf = _depths(tree, rank, levels, False)
    P = lambda u, v: (tree_x0 + tree_w * v, u)
    draw = _tree_drawer(els, lc, lw, s['dendro_branch'], P)
    ru, rv = draw(tree, leaf_u, v_node, v_leaf); rx, ry = P(ru, rv)
    els.append(G.element('line', 'Árvore: raiz', geometry=[rx - 14, ry, rx, ry], color=lc, width=lw, role='edge'))
    hx = leaf_xx + 8; head_w = 118
    for k in classes:
        y = leaf_u[k]; c = color[k]; pct = classes[k]['Percentual']
        tip = _bar_tip(s); boxes = s['dendro_boxes'] and not tip and not _bar_box(s)
        if _bar_box(s):
            bh = min(band - 6, 58.0); gauge_box(els, s, k, c, pct, pct_max, hx, y - bh / 2, head_w, bh, 15, 13, fam)
        if boxes:
            els.append(G.element('rect', f'Classe {k}: caixa', geometry=[0, -band / 2 + 3, head_w, band - 6], x=hx, y=y, color=c, fill=c, width=0,
                                 role='class_box', data_ref=f'classe {k}'))
            tc = _contrast(c)
        else:
            tc = c
        bars_in = s['dendro_pct_bars'] and not _bar_at_foot(s) and not tip and not _bar_box(s); bh = min(s['dendro_bar_size'], max(4, band * 0.18))
        dy = -(bh / 2 + 2) if bars_in else 0
        if tip:  # a barrinha começa onde o galho termina; nome em cima, % embaixo
            tc = c; bh = min(s['dendro_bar_size'], max(6, band * 0.3)); pct_gauge(els, s, k, c, pct, pct_max, hx - 8, y - bh / 2, head_w + 8, h=bh)
            dy = 0
        if _bar_box(s):
            pass
        elif tip:
            els.append(G.element('text', f'Classe {k}: nome', text=f'Classe {k}', x=hx + head_w / 2, y=y - bh / 2 - 10, font=15, bold=True,
                                 family=fam, color=c, anchor='middle', vcenter=True, role='class_label', data_ref=f'classe {k}'))
            els.append(G.element('text', f'Classe {k}: percentual', text=f'{fmt(pct)}%', x=hx + head_w / 2, y=y + bh / 2 + 10, font=13,
                                 family=fam, color=c, anchor='middle', vcenter=True, role='class_label', data_ref=f'classe {k}'))
        else:
            els.append(G.element('text', f'Classe {k}: nome', text=f'Classe {k}', x=hx + head_w / 2, y=y - 10 + dy, font=15, bold=True, family=fam,
                                 color=tc, anchor='middle', vcenter=True, role='class_label', data_ref=f'classe {k}'))
            els.append(G.element('text', f'Classe {k}: percentual', text=f'{fmt(pct)}%', x=hx + head_w / 2, y=y + 11 + dy, font=13,
                                 family=fam, color=tc, anchor='middle', vcenter=True, role='class_label', data_ref=f'classe {k}'))
        if bars_in:
            bw = head_w - 20
            pct_gauge(els, s, k, tc if s['dendro_boxes'] else c, pct, pct_max, hx + 10, y + 21 + dy, bw,
                      bg=c if s['dendro_boxes'] else None, h=bh)
        ws = words[k]; wx0 = hx + head_w + 12; wx1 = W - 24
        if _bar_at_foot(s):
            gw = min(130, W * 0.13); wx1 -= gw + 14
            pct_gauge(els, s, k, c, pct, pct_max, W - 24 - gw, y - bh / 2, gw, h=bh)
        if not ws:
            continue
        sizes = _word_rows(ws, s, s['label_max'], s['label_min'])
        for scale in (1.0, 0.85, 0.72, 0.6, 0.5):
            lines = []; cur = []; xw = 0
            for p, z in sizes:
                z *= scale; text = wtext(p, ' ')
                tw = text_width(text, z, False, fam) + z * 0.6
                if cur and xw + tw > wx1 - wx0:
                    lines.append(cur); cur = []; xw = 0
                cur.append((p, z, text, xw)); xw += tw
            if cur:
                lines.append(cur)
            height = sum(max(z for _, z, _, _ in ln) * 1.2 for ln in lines)
            if height <= band - 6:
                break
        yy = y - height / 2
        for ln in lines:
            lh = max(z for _, z, _, _ in ln) * 1.2
            for p, z, text, xo in ln:
                els.append(G.element('text', f"Classe {k}: {p['Forma']}", text=text, x=wx0 + xo, y=yy + lh / 2, font=round(z, 1), family=fam,
                                     color=wcolor(k), anchor='start', vcenter=True, role='label', data_ref=p['Forma']))
            yy += lh


def _dendro_polar(els, s, tree, classes, words, color, W, y_top, y_bot, rank, levels, wcolor, wtext, full):
    """Dendrograma circular: em leque (meio círculo, raiz embaixo) ou radial (círculo inteiro, raiz no centro)."""
    fam = s['font_family']; K = len(classes); lw = s['dendro_line_width']; lc = s['dendro_line_color']
    if full:
        cx, cy = W / 2, (y_top + y_bot) / 2; R = min(W / 2 - 40, (y_bot - y_top) / 2 - 10) * 0.86; ky = 1.0
        a0, a1 = -math.pi / 2, 3 * math.pi / 2
    else:  # o leque se alonga na vertical para ocupar a altura livre
        cx, cy = W / 2, y_bot - 16; R = min(W / 2 - 40, y_bot - y_top - 26) * 0.9
        ky = max(1.0, min(1.45, (y_bot - y_top - 40) / R)); a0, a1 = math.pi, 2 * math.pi
    step = (a1 - a0) / K; leaf_u = {k: a0 + step * (k - 0.5) for k in classes}
    at = lambda a, r: (cx + r * math.cos(a), cy + r * ky * math.sin(a))
    has_words = any(words.values())
    hn = max(10, s['label_max'] * 0.52); hp = hn * 0.85
    head = {k: (max(text_width(f'Classe {k}', hn, True, fam), text_width(f"{fmt(classes[k]['Percentual'])}%", hp, False, fam)) + 14,
                hn * 1.3 + hp * 1.25 + 8 + (min(s['dendro_bar_size'], 14) + 6 if s['dendro_pct_bars'] and not _bar_box(s) else 0)) for k in classes}
    if _bar_box(s):  # caixa-barrinha: mais larga, para o nome caber na parte cheia ou na vazia
        head = {k: (w * 1.7, h + 6) for k, (w, h) in head.items()}
    pct_max = max((c['Percentual'] for c in classes.values()), default=1) or 1
    head_half = max(max(w, h) for w, h in head.values()) / 2
    if has_words:  # raio das palavras: o bastante para caberem lado a lado na fatia da classe
        n_max = max(len(w) for w in words.values()) or 1; gap = step * 0.9 / n_max
        r_words = min(max(s['label_max'] * 0.6 / (gap * 0.92), R * 0.42), R * 0.66)
        r_leaf = max(R * 0.16, r_words - 2 * head_half - 30)
    else:
        r_leaf = R * 0.62
    r0 = R * 0.04

    def rect_at(k, r):
        x, y = at(leaf_u[k], r); w, h = head[k]; return (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
    r_head = r_leaf + head_half + 8
    for _ in range(80):  # afasta os cabeçalhos do centro até nenhum encostar no vizinho
        rs = [rect_at(k, r_head) for k in classes]
        if not any(a[0] < b[2] + 4 and a[2] + 4 > b[0] and a[1] < b[3] + 4 and a[3] + 4 > b[1] for i, a in enumerate(rs) for b in rs[i + 1:]):
            break
        r_head += 6
    v_node, v_leaf = _depths(tree, rank, levels, False)
    P = lambda u, v: at(u, r0 + (r_leaf - r0) * v)
    draw = _tree_drawer(els, lc, lw, s['dendro_branch'], P, polar=True)
    draw(tree, leaf_u, v_node, v_leaf)
    if '_uv' in tree:
        rx, ry = P(*tree['_uv'])
        els.append(G.element('ellipse', 'Árvore: raiz', geometry=[-lw * 1.6, -lw * 1.6, lw * 3.2, lw * 3.2], x=rx, y=ry, color=lc, fill=lc,
                             width=0, role='edge'))
    boxes = s['dendro_boxes'] and not _bar_tip(s) and not _bar_box(s)
    for k in classes:
        a = leaf_u[k]; x, y = at(a, r_head); c = color[k]; w, h = head[k]
        # ligação pontilhada da ponta do galho até a borda do cabeçalho
        t_edge = min(w / 2 / (abs(math.cos(a)) or 1e-9), h / 2 / (abs(ky * math.sin(a)) or 1e-9))
        ex, ey = x - math.cos(a) * t_edge, y - ky * math.sin(a) * t_edge
        els.append(G.element('line', f'Classe {k}: ligação', geometry=[*P(a, 1.0), ex, ey], color=lc, width=max(0.6, lw * 0.6), dash=[3, 3], role='edge'))
        if boxes:
            els.append(G.element('rect', f'Classe {k}: caixa', geometry=[-w / 2, -h / 2, w, h], x=x, y=y, color=c, fill=c, width=0,
                                 role='class_box', data_ref=f'classe {k}'))
        if _bar_box(s):
            gauge_box(els, s, k, c, classes[k]['Percentual'], pct_max, x - w / 2, y - h / 2, w, h, hn, hp, fam); continue
        tc = _contrast(c) if boxes else c
        els.append(G.element('text', f'Classe {k}: nome', text=f'Classe {k}', x=x, y=y - h / 2 + 4, font=round(hn, 1), bold=True, family=fam,
                             color=tc, anchor='middle', role='class_label', data_ref=f'classe {k}'))
        els.append(G.element('text', f'Classe {k}: percentual', text=f"{fmt(classes[k]['Percentual'])}%", x=x, y=y - h / 2 + 4 + hn * 1.3,
                             font=round(hp, 1), family=fam, color=tc, anchor='middle', role='class_label', data_ref=f'classe {k}'))
        if s['dendro_pct_bars']:
            bh = min(s['dendro_bar_size'], 14); bw = max(30, w - 12)
            pct_gauge(els, s, k, tc if boxes else c, classes[k]['Percentual'], pct_max, x - bw / 2, y + h / 2 - bh - 5, bw,
                      bg=c if boxes else None, h=bh)
    if not has_words:
        return
    # palavras em raios, dentro da fatia de cada classe (leitura sempre da esquerda para a direita)
    r_words = max(r_words, r_head + head_half + 10); r_out = R + (34 if full else 26)
    for k in classes:
        ws = words[k]
        if not ws:
            continue
        a = leaf_u[k]; n = len(ws); wedge = step * 0.9; gap = wedge / max(1, n)
        z_cap = max(5.0, r_words * gap * 0.92)
        for j, (p, z) in enumerate(_word_rows(ws, s, s['label_max'] * 0.85, s['label_min'] * 0.85)):
            ang = a - wedge / 2 + gap * (j + 0.5); text = wtext(p, ' '); z = min(z, z_cap)
            room = max(20.0, r_out - r_words); tw = text_width(text, z, False, fam)
            if tw > room:
                z *= room / tw
            x, y = at(ang, r_words)
            deg = math.degrees(math.atan2(ky * math.sin(ang), math.cos(ang)))  # direção do raio (no leque alongado também)
            left = math.cos(ang) < -1e-9
            els.append(G.element('text', f"Classe {k}: {p['Forma']}", text=text, x=x, y=y, font=round(z, 1), family=fam, color=wcolor(k),
                                 anchor='end' if left else 'start', vcenter=True, angle=round(deg + 180 if left else deg, 2),
                                 bold=j == 0 and s['label_bold_share'] <= 100, role='label', data_ref=p['Forma']))


# ------------------------------------------------------------------ AFC
_EXT = re.compile(r'\.(txt|pdf|docx?|odt|rtf|md|csv|xlsx?|html?)$', re.I)


def short_name(name, mode, n, index, prefix='G'):
    """Nome de uma classe/modalidade como aparece no plano: completo, abreviado, código curto ou número."""
    name = str(name); base = _EXT.sub('', name).strip() or name
    if mode == AFC_NAMES[3]:
        return f'{prefix}{index + 1}'
    if mode == AFC_NAMES[2]:
        parts = [x for x in re.split(r'[\s_]+', base) if x]
        code = parts[0] if parts else base
        if len(code) < 3 and len(parts) > 1:
            code = ' '.join(parts[:2])
        base = code
    elif mode == AFC_NAMES[0]:
        return name
    n = max(3, int(n))
    return base if len(base) <= n else base[:n - 1].rstrip(' _-.,;') + '…'


def afc_chart(afc, style=None, title='Análise Fatorial de Correspondência', group_key='Classe', score_key='Chi2', group_name=None):
    s = complete(style, 'afc'); fam = s['font_family']; cols = s['colors']
    if not afc:
        els, W, H, _, _ = _frame(s, title, 'AFC indisponível: são necessários ao menos dois grupos e duas formas.')
        return _finish(els)
    inertia = afc['inertia']; dims = sum(1 for k in ('F1', 'F2', 'F3') if k in afc['points'][0])
    ax_a, ax_b = {'1 × 2': (1, 2), '1 × 3': (1, 3), '2 × 3': (2, 3)}.get(s['afc_axes'], (1, 2))
    if ax_b > dims:
        ax_a, ax_b = 1, min(2, dims)
    one_d = dims < 2
    full_name = group_name or (lambda g: f'Classe {g}')
    groups = sorted({p[group_key] for p in afc['points']}, key=lambda g: (str(type(g)), g))
    gindex = {g: i for i, g in enumerate(groups)}; prefix = 'C' if group_key == 'Classe' else 'G'
    numbered = s['afc_group_names'] == AFC_NAMES[3]
    mode = s['afc_group_names']
    if mode == AFC_NAMES[2] and len({short_name(full_name(g), mode, s['afc_name_chars'], 0) for g in groups}) < len(groups):
        mode = AFC_NAMES[1]  # o código curto repetiria nomes (ex.: "Classe"): usa a abreviação
    group_name = lambda g: short_name(full_name(g), mode, s['afc_name_chars'], gindex[g], prefix)
    shortened = any(group_name(g) != str(full_name(g)) for g in groups)
    show_legend = s['legend'] or numbered
    legend_text = lambda g: (f'{group_name(g)} — ' + short_name(full_name(g), AFC_NAMES[1], 48, 0) if shortened else str(full_name(g)))
    color = {g: cols[i % len(cols)] for i, g in enumerate(groups)}
    words = []
    for g in groups:
        ws = sorted((p for p in afc['points'] if p['Tipo'] != 'classe' and p['Tipo'] != 'modalidade' and p[group_key] == g),
                    key=lambda p: -p[score_key])[:int(s['afc_words'])]
        words += ws
    centers = [p for p in afc['points'] if p['Tipo'] in ('classe', 'modalidade')] if s['afc_groups'] else []
    note = (f"Fator {ax_a}: {fmt(inertia[ax_a - 1])}% da inércia" + ('' if one_d else f" • Fator {ax_b}: {fmt(inertia[ax_b - 1])}%") +
            (' • posições das palavras ajustadas para não se sobreporem' if s['declutter'] else '') + ' • GraphoriText')
    legend_w = 0
    if show_legend:
        legend_w = min(340, 40 + max(text_width(legend_text(g), 13, False, fam) for g in groups))
    els, W, H, y_top, y_bot = _frame(s, title, note)
    x0, y0, x1, y1 = _rgn(s, W, y_top, y_bot, legend_w)
    ts = s['tick_size']; x0 += 0 if one_d else ts * 1.9; y1 -= ts * 1.9   # margens para os títulos dos fatores
    pad = s['label_max'] * 2.2
    allp = words + centers
    xs = [p[f'F{ax_a}'] for p in allp] or [0]; ys = [0.0 if one_d else p[f'F{ax_b}'] for p in allp] or [0]
    mx = max(abs(v) for v in xs) or 1; my = max(abs(v) for v in ys) or 1
    X = lambda v: (x0 + x1) / 2 + v / mx * ((x1 - x0) / 2 - pad)
    Y = lambda v: (y0 + y1) / 2 - v / my * ((y1 - y0) / 2 - s['label_max'])
    dash = [5, 5]
    els.append(G.element('line', f'Eixo do fator {ax_a}', geometry=[x0, Y(0), x1, Y(0)], color=s['axis_color'], width=s['axis_width'], dash=dash, role='axis'))
    if not one_d:
        els.append(G.element('line', f'Eixo do fator {ax_b}', geometry=[X(0), y0, X(0), y1], color=s['axis_color'], width=s['axis_width'], dash=dash, role='axis'))
    tc = col(s, 'tick_color')
    smax = max((p[score_key] for p in words), default=1) or 1
    items = []
    for p in words:
        z = s['label_min'] + (s['label_max'] - s['label_min']) * math.sqrt(max(0.0, p[score_key]) / smax)
        items.append((p, show(p['Elemento'], s), round(z, 1), False))
    gsize = s['afc_group_size'] or (s['label_max'] * (0.8 if len(groups) > 6 else 1.05))
    for p in centers:
        items.append((p, group_name(p[group_key]), gsize, True))
    anchor_pos = {i: (X(p[f'F{ax_a}']), Y(0.0 if one_d else p[f'F{ax_b}'])) for i, (p, *_rest) in enumerate(items)}
    pos = dict(anchor_pos)
    fit = 1.0
    if s['declutter']:
        for factor in ((1.0, 0.9, 0.8, 0.7, 0.62) if s['auto_fit'] else (1.0,)):
            boxes = {}
            for i, (p, text, z, strong) in enumerate(items):
                zz = z * factor
                w = text_width(text, zz, strong, fam) * 1.02 + (14 if strong else 0) + s['spread']; h = zz * (1.4 if strong else 1.2) + s['spread'] / 2
                boxes[i] = (-w / 2, -h / 2, w / 2, h / 2)
            pos, left = _declutter(anchor_pos, boxes, (x0, y0, x1, y1))
            fit = factor
            if not left:
                break
    items = [(p, text, round(z * fit, 1), strong) for p, text, z, strong in items]
    if s['afc_points']:
        for i, (p, text, z, strong) in enumerate(items):
            ax_, ay_ = anchor_pos[i]; lx, ly = pos[i]; c = color[p[group_key]]
            if math.hypot(lx - ax_, ly - ay_) > z * 0.9:
                els.append(G.element('line', f'Ligação: {text}', geometry=[ax_, ay_, lx, ly], color=c, width=0.8, opacity=0.6, role='leader'))
            r = s['marker_size'] * (0.8 if strong else 0.45)
            els.append(G.element('ellipse', f'Ponto: {text}', geometry=[-r, -r, 2 * r, 2 * r], x=ax_, y=ay_, color=c, fill=c, width=0,
                                 role='node', data_ref=p['Elemento']))
    extras = {}
    for i, (p, text, z, strong) in enumerate(items):
        if strong:
            continue
        lx, ly = pos[i]
        back, extras[i] = label_backing(s, f'Fundo da palavra: {text}', text, z, False, fam, dict(x=lx, y=ly, anchor='middle', vcenter=True),
                                        p['Elemento'], s['background'] or '#FFFFFF')
        els += back
    for i, (p, text, z, strong) in enumerate(items):
        lx, ly = pos[i]; c = color[p[group_key]]
        if strong:
            w = text_width(text, z, True, fam) + 12; h = z * 1.32
            els.append(G.element('rect', f'Caixa: {text}', geometry=[-w / 2, -h / 2, w, h], x=lx, y=ly, color=c, fill=c, width=0, role='class_box',
                                 data_ref=str(p[group_key])))
        els.append(G.element('text', ('Grupo: ' if strong else 'Palavra: ') + text, text=text, x=lx, y=ly, font=z, bold=strong, family=fam,
                             color=_contrast(c) if strong else c, anchor='middle', vcenter=True, role='class_label' if strong else 'label',
                             data_ref=p['Elemento'], **extras.get(i, {})))
    els.append(G.element('text', f'Título do fator {ax_a}', text=f'Fator {ax_a} ({fmt(inertia[ax_a - 1])}% da inércia)', x=(x0 + x1) / 2,
                         y=y1 + ts * 0.5, font=ts, family=fam, color=tc, anchor='middle', role='axis_title'))
    if not one_d:
        els.append(G.element('text', f'Título do fator {ax_b}', text=f'Fator {ax_b} ({fmt(inertia[ax_b - 1])}% da inércia)', x=x0 - ts * 1.2,
                             y=(y0 + y1) / 2, font=ts, family=fam, color=tc, anchor='middle', vcenter=True, angle=-90, role='axis_title'))
    if show_legend:
        lx = W - legend_w - 10; ly = y_top + 6; lc = col(s, 'legend_color')
        els.append(G.element('text', 'Legenda: título', text='Grupos' if group_key != 'Classe' else 'Classes', x=lx, y=ly, font=14, bold=True,
                             family=fam, color=lc, role='legend'))
        step = min(24, max(15, (y_bot - ly - 40) / max(1, len(groups)))); fs_leg = min(13, step * 0.6)
        for k, g in enumerate(groups):
            yy = ly + 30 + k * step; c = color[g]
            if yy > y_bot:
                break
            els.append(G.element('ellipse', f'Legenda: cor {k + 1}', geometry=[-6, -6, 12, 12], x=lx + 6, y=yy, color=c, fill=c, width=0, role='legend'))
            els.append(G.element('text', f'Legenda: {g}', text=legend_text(g), x=lx + 18, y=yy, font=round(fs_leg, 1), family=fam, color=lc,
                                 anchor='start', vcenter=True, role='legend'))
    return _finish(els)


# ------------------------------------------------------------------ Zipf
def zipf_chart(result, style=None, title='Distribuição de frequências (Zipf)'):
    s = complete(style, 'zipf'); fam = s['font_family']; c0 = s['colors'][0]; tc = col(s, 'tick_color')
    summ = {r['Medida']: r['Valor'] for r in result['summary']}
    note = (f"Formas: {fmt(summ.get('Formas distintas', 0))} • ocorrências: {fmt(summ.get('Ocorrências (palavras)', 0))} • "
            f"hápax: {fmt(summ.get('Hápax (formas com 1 ocorrência)', 0))} • escalas logarítmicas • GraphoriText")
    els, W, H, y_top, y_bot = _frame(s, title, note)
    pts = result['zipf']
    if not pts:
        return _finish(els)
    ts = s['tick_size']; ls = s['label_size']
    x0 = 30 + ts * 4 + ls * 1.6; x1 = W - 40; y0 = y_top + 10; y1 = y_bot - ts * 1.8 - ls * 1.8
    rmax = max(p[0] for p in pts); fmax = max(p[1] for p in pts)
    dx = max(1, math.ceil(math.log10(rmax))); dy = max(1, math.ceil(math.log10(fmax)))
    X = lambda r: x0 + (x1 - x0) * math.log10(r) / dx
    Y = lambda f: y1 - (y1 - y0) * math.log10(max(f, 1)) / dy
    for d in range(dx + 1):
        x = X(10 ** d)
        if s['grid'] and d:
            els.append(G.element('line', f'Grade x {d}', geometry=[x, y0, x, y1], color=s['grid_color'], width=1, dash=[4, 4] if s['grid_dash'] else None, role='grid'))
        if s['zipf_ticks']:
            els.append(G.element('text', f'Número x {d}', text=fmt(10 ** d), x=x, y=y1 + 7, font=ts, family=fam, color=tc, anchor='middle', role='tick'))
    for d in range(dy + 1):
        y = Y(10 ** d)
        if s['grid'] and d:
            els.append(G.element('line', f'Grade y {d}', geometry=[x0, y, x1, y], color=s['grid_color'], width=1, dash=[4, 4] if s['grid_dash'] else None, role='grid'))
        if s['zipf_ticks']:
            els.append(G.element('text', f'Número y {d}', text=fmt(10 ** d), x=x0 - 8, y=y, font=ts, family=fam, color=tc, anchor='end', vcenter=True, role='tick'))
    a = dict(color=s['axis_color'], width=s['axis_width'], role='axis')
    els.append(G.element('line', 'Eixo x', geometry=[x0, y1, x1, y1], **a)); els.append(G.element('line', 'Eixo y', geometry=[x0, y0, x0, y1], **a))
    els.append(G.element('text', 'Título do eixo x', text='Posição da forma (ordem de frequência)', x=(x0 + x1) / 2, y=y1 + ts * 1.6 + 10, font=ls,
                         family=fam, color=tc, anchor='middle', role='axis_title'))
    els.append(G.element('text', 'Título do eixo y', text='Frequência', x=34, y=(y0 + y1) / 2, font=ls, family=fam, color=tc, anchor='middle',
                         vcenter=True, angle=-90, role='axis_title'))
    if s['zipf_line']:
        d = 'M ' + ' L '.join(f'{X(r):.2f} {Y(f):.2f}' for r, f in pts)
        els.append(G.element('path', 'Curva de Zipf', d=d, x=0, y=0, color=c0, fill='', width=2, role='edge'))
    if s['zipf_points']:
        m = s['marker_size'] * 0.5
        for r, f in pts:
            els.append(G.element('ellipse', f'Ponto {r}', geometry=[-m, -m, 2 * m, 2 * m], x=X(r), y=Y(f), color=c0, fill=c0, width=0,
                                 role='node', data_ref=str(r)))
    return _finish(els)


# ------------------------------------------------------- órbita lexical
ORBIT_LAYOUTS = ['Raios', 'Órbitas (anéis de força)', 'Galáxia', 'Constelação', 'Bolhas', 'Pétalas']
ORBIT_MEASURES = {'Log-verossimilhança (G²)': 'G2', 'χ²': 'Chi2', 'Informação mútua (MI)': 'MI', 'Delta P (direcional)': 'DeltaP'}
_SKY = dict(background='#0B1020', text_color='#E8ECF6', note_color='#8F9BB8', title_color='', label_color='', edge_label_color='')


def _rng(seed):
    """Gerador pseudoaleatório determinístico (o mesmo gráfico sempre sai igual)."""
    state = [zlib.crc32(str(seed).encode()) or 1]

    def nxt():
        state[0] = (1103515245 * state[0] + 12345) % 2147483648
        return state[0] / 2147483648
    return nxt


def _starfield(els, W, y0, y1, n, seed):
    r = _rng(seed)
    for k in range(n):
        x, y, s_ = r() * W, y0 + r() * (y1 - y0), 0.4 + 1.6 * r() ** 3
        els.append(G.element('ellipse', f'Estrela de fundo {k + 1}', geometry=[-s_, -s_, 2 * s_, 2 * s_], x=round(x, 1), y=round(y, 1),
                             color='#FFFFFF', fill='#FFFFFF', width=0, opacity=round(0.25 + 0.6 * r(), 2), role='decor', locked=True))


def _glow(els, name, x, y, r, colors, steps=6, alpha=0.10):
    """Brilho suave: círculos concêntricos translúcidos (funciona igual no SVG, PNG e PDF)."""
    for k in range(steps, 0, -1):
        rr = r * (1 + 0.16 * k); c = colors[k % len(colors)]
        els.append(G.element('ellipse', f'{name}: brilho {k}', geometry=[-rr, -rr, 2 * rr, 2 * rr], x=x, y=y, color=c, fill=c, width=0,
                             opacity=round(alpha * (steps - k + 1) / steps, 3), role='halo'))


def nucleus_chart(result, style=None, title='Órbita lexical'):
    """Órbita lexical: o núcleo (palavra ou grupo) no centro e as palavras associadas em volta.

    A força da associação (G², χ², MI ou Delta P, à escolha) define distância, tamanho e espessura: mais forte = mais perto,
    maior e mais grosso. Layouts: raios, órbitas (anéis de força), galáxia, constelação, bolhas e pétalas.
    """
    s = complete(style, 'nucleo'); layout = s.get('nucleo_layout', 'Raios')
    dark = layout in ('Galáxia', 'Constelação') and s.get('nucleo_dark', True)
    if dark:
        s = dict(s, **_SKY)
    fam = s['font_family']; cols = s['colors']; st = result['stats']; core = result['core']
    key = ORBIT_MEASURES.get(s.get('nucleo_measure'), 'G2')
    val = lambda a: a.get(key, a['Chi2'])
    sig = lambda a: a.get('_pb', a.get('_p', 1)) <= 0.05 and a['Chi2'] > 0
    note = (f"Núcleo em {st['segmentos_com_nucleo']} de {st['segmentos']} segmentos ({fmt(st['percentual'])}%) • força: "
            f"{s.get('nucleo_measure', 'G²')} • tracejado = não significativo (p corrigido > 0,05) • órbita lexical, GraphoriText")
    els, W, H, y_top, y_bot = _frame(s, title, note)
    cx, cy = W / 2, (y_top + y_bot) / 2; Rmax = min(W / 2 - 40, (y_bot - y_top) / 2 - 10)
    bg = s['background'] or '#FFFFFF'; c0 = cols[0]
    assoc = [a for a in result['associations'] if a['Chi2'] > 0 or s['nucleo_show_neg']]
    if s['nucleo_only_sig']:
        assoc = [a for a in assoc if sig(a)]
    assoc = sorted(assoc, key=lambda a: -abs(val(a)))[:int(s['nucleo_words'])]
    n = len(assoc)
    tr = lambda v: math.log1p(abs(v)) if key in ('G2', 'Chi2') else abs(v)
    lo = min((tr(val(a)) for a in assoc), default=0.0); hi = max((tr(val(a)) for a in assoc), default=1.0)
    force = [(tr(val(a)) - lo) / ((hi - lo) or 1.0) for a in assoc]
    if dark:
        _starfield(els, W, y_top - 10, y_bot, 160 if layout == 'Galáxia' else 110, 'ceu' + ''.join(core))
    # ---- núcleo
    comp = {c['Palavra']: c['Segmentos'] for c in result['composition']}; cmax = max(comp.values(), default=1) or 1
    sizes = {w: s['label_min'] + (s['label_max'] - s['label_min']) * math.sqrt(comp.get(w, 0) / cmax) for w in core}
    inner_w = max((text_width(show(w, s), sizes[w], True, fam) for w in core), default=40); inner_h = sum(z * 1.2 for z in sizes.values())
    rc = max(40, min(Rmax * (0.24 if layout == 'Bolhas' else 0.30), 0.56 * math.hypot(inner_w, inner_h)))
    # ---- posições
    pos = {}; bubble = {}
    if layout == 'Órbitas (anéis de força)':
        rings = 3; radii = [rc + (Rmax - rc) * (k + 1) / (rings + 0.35) for k in range(rings)]
        band = [min(rings - 1, int((1 - f) * rings)) for f in force]
        for k in range(rings):
            idx = [i for i in range(n) if band[i] == k]
            for j, i in enumerate(idx):
                ang = -math.pi / 2 + 2 * math.pi * j / max(1, len(idx)) + k * 0.45
                pos[i] = (cx + radii[k] * math.cos(ang), cy + radii[k] * math.sin(ang))
    elif layout == 'Galáxia':
        for i in range(n):  # dois braços em espiral; as mais fortes perto do centro
            arm = i % 2; t = (i // 2 + 1) / max(1, (n + 1) // 2)
            r = rc + 30 + (Rmax - rc - 30) * t ** 0.8; ang = arm * math.pi + 3.4 * t - math.pi / 3
            pos[i] = (cx + r * math.cos(ang), cy + 0.82 * r * math.sin(ang))
    elif layout == 'Bolhas':
        placed = [(cx, cy, rc + 6)]
        for i in range(n):
            br = 22 + 30 * force[i] ** 0.8; bubble[i] = br; t = 0.0
            while True:
                rr = rc + br + 6 + 2.2 * t; ang = -math.pi / 2 + 0.55 * t
                x, y = cx + rr * math.cos(ang), cy + 0.8 * rr * math.sin(ang)
                if all(math.hypot(x - px, y - py) >= br + pr + 4 for px, py, pr in placed) or t > 4000:
                    break
                t += 1
            placed.append((x, y, br)); pos[i] = (x, y)
    else:  # Raios, Constelação, Pétalas: ângulo de ouro, distância pela força
        for i in range(n):
            ang = -math.pi / 2 + i * 2.399963
            dist = rc + 34 + (Rmax - rc - 50) * ((1 - force[i]) if s['nucleo_distance'] else 0.55)
            pos[i] = (cx + dist * math.cos(ang), cy + dist * math.sin(ang))
    zsize = [s['label_min'] + (s['label_max'] - s['label_min']) * f for f in force]
    texts = [show(a['Forma'], s) for a in assoc]
    if s['declutter'] and n and layout != 'Bolhas':
        boxes = {}; anchors = {}
        for i in range(n):
            w = text_width(texts[i], zsize[i], False, fam) + s['spread'] + (14 if layout in ('Constelação', 'Galáxia') else 0)
            h = zsize[i] * 1.25 + s['spread'] / 2
            boxes[f'w{i:04d}'] = (-w / 2, -h / 2, w / 2, h / 2); anchors[f'w{i:04d}'] = pos[i]
        boxes['__n'] = (-rc - 10, -rc - 10, rc + 10, rc + 10); anchors['__n'] = (cx, cy)
        p2, _ = _declutter(anchors, boxes, (24, y_top, W - 24, y_bot))
        dx, dy = cx - p2['__n'][0], cy - p2['__n'][1]
        pos = {i: (p2[f'w{i:04d}'][0] + dx, p2[f'w{i:04d}'][1] + dy) for i in range(n)}
    colr = lambda i: cols[i % len(cols)] if layout in ('Pétalas', 'Bolhas', 'Galáxia') else (c0 if assoc[i]['Chi2'] > 0 else
                                                                                           (cols[1] if len(cols) > 1 else '#999999'))
    # ---- fundo do layout
    if layout == 'Órbitas (anéis de força)':
        for k, r in enumerate(radii):
            els.append(G.element('ellipse', f'Órbita {k + 1}', geometry=[-r, -r, 2 * r, 2 * r], x=cx, y=cy, color=mix(c0, bg, 0.55), fill='',
                                 width=1.2, dash=[3, 5], role='grid'))
    if layout == 'Galáxia':
        for arm in range(2):
            pts = []
            for k in range(60):
                t = k / 59; r = rc + 10 + (Rmax - rc) * t ** 0.8; ang = arm * math.pi + 3.4 * t - math.pi / 3
                pts.append((cx + r * math.cos(ang), cy + 0.82 * r * math.sin(ang)))
            els.append(G.element('path', f'Braço da galáxia {arm + 1}', d='M ' + ' L '.join(f'{x:.1f} {y:.1f}' for x, y in pts), x=0, y=0,
                                 color=cols[(arm + 1) % len(cols)], fill='', width=22, opacity=0.16, role='halo'))
    # ---- ligações
    for i, a in enumerate(assoc):
        x, y = pos[i]; ang = math.atan2(y - cy, x - cx); f = force[i]
        x0, y0 = cx + rc * math.cos(ang), cy + rc * math.sin(ang)
        width = round(s['edge_min'] + (s['edge_max'] - s['edge_min']) * f, 2); dash = None if sig(a) else [5, 4]
        if layout == 'Bolhas':
            continue
        if layout == 'Pétalas':
            mx, my = (x0 + x) / 2, (y0 + y) / 2; k = 0.28
            cx1, cy1 = mx - (y - y0) * k, my + (x - x0) * k
            els.append(G.element('path', f"Pétala: {a['Forma']}", d=f'M {x0:.1f} {y0:.1f} Q {cx1:.1f} {cy1:.1f} {x:.1f} {y:.1f}', x=0, y=0,
                                 color=colr(i), fill='', width=width, opacity=s['edge_opacity'] / 100, dash=dash, role='edge', data_ref=a['Forma']))
            continue
        ec = colr(i) if layout != 'Constelação' else '#C9D6FF'
        op = s['edge_opacity'] / 100 * (0.35 if layout in ('Galáxia', 'Constelação') else 1)
        els.append(G.element('line', f"Ligação: núcleo — {a['Forma']}", geometry=[round(x0, 2), round(y0, 2), round(x, 2), round(y, 2)], color=ec,
                             width=width if layout != 'Constelação' else max(0.6, width * 0.45), opacity=round(op, 3), dash=dash, role='edge',
                             data_ref=a['Forma']))
        if s['nucleo_values']:
            mx, my = (x0 + x) / 2, (y0 + y) / 2; fs = max(7, s['label_min'] * 0.7); txt = fmt(round(val(a), 1 if key in ('G2', 'Chi2') else 3))
            back, extra = label_backing(s, f"Fundo do valor: {a['Forma']}", txt, fs, False, fam, dict(x=mx, y=my, anchor='middle', vcenter=True),
                                        a['Forma'], bg)
            els += back
            els.append(G.element('text', f"Valor: {a['Forma']}", text=txt, x=mx, y=my, font=round(fs, 1), family=fam, color=col(s, 'edge_label_color'),
                                 anchor='middle', vcenter=True, role='edge_label', data_ref=a['Forma'], **extra))
    if layout == 'Constelação' and n > 2:  # linhas finas entre vizinhas, como numa carta celeste
        order = sorted(range(n), key=lambda i: math.atan2(pos[i][1] - cy, pos[i][0] - cx))
        for j in range(len(order)):
            i, k = order[j], order[(j + 1) % len(order)]
            if math.hypot(pos[i][0] - pos[k][0], pos[i][1] - pos[k][1]) < Rmax * 0.8:
                els.append(G.element('line', f'Constelação {j + 1}', geometry=[round(pos[i][0], 1), round(pos[i][1], 1), round(pos[k][0], 1),
                                                                            round(pos[k][1], 1)], color='#8FA3D9', width=0.6, opacity=0.35, role='decor'))
    # ---- esfera do núcleo
    if dark or layout == 'Galáxia':
        _glow(els, 'Núcleo', cx, cy, rc, [c0], steps=6, alpha=0.12)
        core_fill = mix(c0, '#FFFFFF', 0.15) if layout == 'Galáxia' else mix(c0, bg, 0.35)
    else:
        halo = mix(c0, bg, 0.82)
        els.append(G.element('ellipse', 'Núcleo: halo', geometry=[-rc - 10, -rc - 10, 2 * rc + 20, 2 * rc + 20], x=cx, y=cy, color=halo, fill=halo,
                             width=0, opacity=0.8, role='halo', data_ref='núcleo'))
        core_fill = mix(c0, bg, 0.55)
    els.append(G.element('ellipse', 'Núcleo: esfera', geometry=[-rc, -rc, 2 * rc, 2 * rc], x=cx, y=cy, color=c0 if not dark else '#FFFFFF',
                         fill=core_fill, width=2.5 if not dark else 1.2, role='node', data_ref='núcleo'))
    fit = min(1.0, 1.7 * rc / max(inner_w, 1), 1.6 * rc / max(inner_h, 1)); y = cy - inner_h * fit / 2
    for w in core:
        z = sizes[w] * fit
        els.append(G.element('text', f'Núcleo: {w}', text=show(w, s), x=cx, y=y + z * 0.6, font=round(z, 1), bold=True, family=fam,
                             color=_contrast(core_fill), anchor='middle', vcenter=True, role='class_label', data_ref=w))
        y += z * 1.2
    # ---- palavras
    for i, a in enumerate(assoc):
        x, y = pos[i]; z = zsize[i]; f = force[i]
        if layout == 'Bolhas':
            br = bubble[i]; c = colr(i)
            els.append(G.element('ellipse', f"Bolha: {a['Forma']}", geometry=[-br, -br, 2 * br, 2 * br], x=x, y=y, color=c, fill=mix(c, bg, 0.25),
                                 width=0 if sig(a) else 1.5, dash=None if sig(a) else [3, 3], role='node', data_ref=a['Forma']))
            zz = min(z, 1.7 * br / max(1, text_width(texts[i], 1, False, fam)), br * 0.9)
            els.append(G.element('text', f"Palavra: {a['Forma']}", text=texts[i], x=x, y=y, font=round(max(6, zz), 1), bold=f >= 0.75, family=fam,
                                 color=_contrast(mix(c, bg, 0.25)), anchor='middle', vcenter=True, role='label', data_ref=a['Forma']))
            continue
        if layout in ('Constelação', 'Galáxia'):
            sr = 2 + 4 * f; c = '#FFFFFF' if layout == 'Constelação' else colr(i)
            _glow(els, f"Estrela: {a['Forma']}", x, y - z * 0.95, sr * 1.6, [c], steps=3, alpha=0.22)
            els.append(G.element('ellipse', f"Estrela: {a['Forma']}", geometry=[-sr, -sr, 2 * sr, 2 * sr], x=x, y=y - z * 0.95, color=c, fill=c,
                                 width=0, role='node', data_ref=a['Forma']))
        lc = (colr(i) if layout == 'Pétalas' else col(s, 'label_color')) if a['Chi2'] > 0 else (cols[1] if len(cols) > 1 else '#999999')
        back, extra = label_backing(s, f"Fundo da palavra: {a['Forma']}", texts[i], round(z, 1), False, fam, dict(x=x, y=y, anchor='middle', vcenter=True),
                                    a['Forma'], bg)
        els += back
        els.append(G.element('text', f"Palavra: {a['Forma']}", text=texts[i], x=x, y=y, font=round(z, 1), bold=f >= 0.75, family=fam, color=lc,
                             anchor='middle', vcenter=True, role='label', data_ref=a['Forma'], **extra))
    if not assoc:
        els.append(G.element('text', 'Aviso', text='Nenhuma palavra associada com os critérios escolhidos.', x=cx, y=cy + rc + 30, font=14,
                             family=fam, color=s['note_color'], anchor='middle', role='note'))
    return _finish(els)
