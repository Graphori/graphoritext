"""Gráficos como camadas vetoriais editáveis; importação/exportação SVG.

Cada elemento é um dicionário serializável:
    id, type (text|rect|line|ellipse|path|image), name, role, x, y,
    geometry, d (path), text, color (traço/texto), fill, width (espessura),
    font, family, bold, italic, opacity, scale, angle, visible, locked,
    group, data_ref (vínculo com o dado analítico), asset (imagem).

A configuração analítica e os números ficam na análise; o gráfico guarda
apenas a apresentação. Mover ou recolorir uma camada nunca altera os dados.

Resultados externos (IRaMuTeQ e outros):
* SVG — os objetos vetoriais reais (retângulos, linhas, círculos, caminhos,
  textos) são recuperados como camadas; elementos não suportados são
  relatados. Textos que o exportador converteu em contornos (glifos) chegam
  como caminhos — editáveis como forma, não como texto.
* PNG/JPG — a imagem é importada como camada-base bloqueada. Opcionalmente,
  palavras (OCR local) e conexões/barras são *reconstruídas* como camadas
  sobrepostas; é uma aproximação visual marcada como tal, não uma recuperação
  dos dados nem do texto original. Rotinas de reconstrução: ocr_png,
  detectar_tentaculos e detectar_chd.
"""
import base64
import copy
import hashlib
import json
import math
import re
from xml.etree import ElementTree as ET

SVG_NS = 'http://www.w3.org/2000/svg'
PALETTES = {
    'Marca GraphoriText': ['#4889DF', '#E13C88', '#EEB143', '#54C054', '#2B2F38', '#8FB8EE'],
    'Alta distinção (Okabe–Ito)': ['#0072B2', '#E69F00', '#009E73', '#CC79A7', '#F0E442', '#56B4E9'],
    'Protanopia': ['#0072B2', '#F0E442', '#009E73', '#56B4E9', '#000000', '#999999'],
    'Deuteranopia': ['#0072B2', '#E69F00', '#CC79A7', '#56B4E9', '#000000', '#F0E442'],
    'Tritanopia': ['#D55E00', '#009E73', '#CC79A7', '#000000', '#999999', '#E69F00'],
    'Monocromática': ['#111111', '#444444', '#777777', '#AAAAAA', '#D0D0D0', '#F2F2F2'],
}
DEFAULTS = dict(x=0, y=0, color='#173e52', fill='', width=1, font=14, family='Segoe UI', bold=False, italic=False,
                opacity=1.0, scale=1, angle=0, visible=True, locked=False, group='', role='', data_ref='', anchor='start', vcenter=False, dash=None,
                halo=0, halo_color='', halo_opacity=1.0)  # halo: contorno da cor do fundo em volta das letras (esconde as linhas)


def element(type_, name, **kw):
    e = dict(DEFAULTS); e.update(type=type_, name=name); e.update(kw)
    e.setdefault('id', 'e' + hashlib.sha1(f'{type_}|{name}|{kw.get("x")}|{kw.get("y")}|{kw.get("geometry")}'.encode()).hexdigest()[:10])
    return e


def normalize(elements):
    """Completa campos ausentes (gráficos da 0.4) e garante IDs únicos."""
    seen = set(); out = []
    for i, e in enumerate(elements):
        e = dict(DEFAULTS, **e)
        if e.get('type') == 'rect' and not e.get('fill'):
            e['fill'] = e['color']
        if not e.get('id') or e['id'] in seen:
            e['id'] = f'e{i:04d}'
        seen.add(e['id']); out.append(e)
    return out


# ------------------------------------------------------------- construtores
def frequency_chart(rows, top=12, title='Frequência das formas selecionadas', palette='Marca GraphoriText', style=None):
    """Gráfico de barras; o desenho fica em ``chart_styles`` (modelos estilísticos)."""
    import chart_styles as S
    style = dict(style or {}); style.setdefault('palette', palette)
    return S.frequency_chart(rows, top, style, title)


def similitude_chart(result, positions, title=None, palette='Marca GraphoriText', style=None):
    import chart_styles as S
    style = dict(style or {}); style.setdefault('palette', palette)
    return S.similitude_chart(result, positions, style, title)


# -------------------------------------------------------------- caminhos SVG
_NUM = r'[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?'


def parse_path(d):
    """Converte um ``d`` SVG em segmentos absolutos: [('M',x,y),('L',x,y),
    ('C',x1,y1,x2,y2,x,y),('Q',x1,y1,x,y),('Z',)]. Arcos viram linhas."""
    toks = re.findall(r'[MmLlHhVvCcSsQqTtAaZz]|' + _NUM, d or '')
    out = []; i = 0; cmd = None; cx = cy = sx = sy = 0.0; last_ctrl = None

    def num():
        nonlocal i
        v = float(toks[i]); i += 1; return v
    while i < len(toks):
        if re.fullmatch(r'[A-Za-z]', toks[i]):
            cmd = toks[i]; i += 1
            if cmd in 'Zz':
                out.append(('Z',)); cx, cy = sx, sy; continue
        if cmd is None:
            break
        rel = cmd.islower(); c = cmd.upper()
        try:
            if c == 'M':
                x, y = num(), num()
                if rel: x += cx; y += cy
                out.append(('M', x, y)); cx, cy = sx, sy = x, y; cmd = 'l' if rel else 'L'
            elif c == 'L':
                x, y = num(), num()
                if rel: x += cx; y += cy
                out.append(('L', x, y)); cx, cy = x, y
            elif c == 'H':
                x = num() + (cx if rel else 0); out.append(('L', x, cy)); cx = x
            elif c == 'V':
                y = num() + (cy if rel else 0); out.append(('L', cx, y)); cy = y
            elif c in 'CS':
                if c == 'C':
                    x1, y1 = num(), num()
                    if rel: x1 += cx; y1 += cy
                else:
                    x1, y1 = (2 * cx - last_ctrl[0], 2 * cy - last_ctrl[1]) if last_ctrl else (cx, cy)
                x2, y2, x, y = num(), num(), num(), num()
                if rel: x2 += cx; y2 += cy; x += cx; y += cy
                out.append(('C', x1, y1, x2, y2, x, y)); last_ctrl = (x2, y2); cx, cy = x, y; continue
            elif c in 'QT':
                if c == 'Q':
                    x1, y1 = num(), num()
                    if rel: x1 += cx; y1 += cy
                else:
                    x1, y1 = (2 * cx - last_ctrl[0], 2 * cy - last_ctrl[1]) if last_ctrl else (cx, cy)
                x, y = num(), num()
                if rel: x += cx; y += cy
                out.append(('Q', x1, y1, x, y)); last_ctrl = (x1, y1); cx, cy = x, y; continue
            elif c == 'A':
                for _ in range(5): num()
                x, y = num(), num()
                if rel: x += cx; y += cy
                out.append(('L', x, y)); cx, cy = x, y
            else:
                i += 1
        except (IndexError, ValueError):
            break
        last_ctrl = None
    return out


def path_to_d(segs):
    parts = []
    for s in segs:
        parts.append(s[0] + (' ' + ' '.join(f'{v:.2f}' for v in s[1:]) if len(s) > 1 else ''))
    return ' '.join(parts)


def transform_segs(segs, m):
    out = []
    for s in segs:
        if s[0] == 'Z':
            out.append(s); continue
        pts = []
        for k in range(1, len(s), 2):
            pts.extend(apply(m, s[k], s[k + 1]))
        out.append((s[0], *pts))
    return out


# -------------------------------------------------------------- matrizes 2D
def mul(a, b):
    return (a[0]*b[0]+a[2]*b[1], a[1]*b[0]+a[3]*b[1], a[0]*b[2]+a[2]*b[3], a[1]*b[2]+a[3]*b[3],
            a[0]*b[4]+a[2]*b[5]+a[4], a[1]*b[4]+a[3]*b[5]+a[5])


def apply(m, x, y):
    return (m[0]*x + m[2]*y + m[4], m[1]*x + m[3]*y + m[5])


def parse_transform(t):
    m = (1, 0, 0, 1, 0, 0)
    for name, args in re.findall(r'(\w+)\s*\(([^)]*)\)', t or ''):
        v = [float(x) for x in re.findall(_NUM, args)]
        if name == 'translate':
            n = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == 'scale':
            n = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == 'rotate':
            a = math.radians(v[0]); c, s = math.cos(a), math.sin(a)
            n = (c, s, -s, c, 0, 0)
            if len(v) == 3:
                n = mul(mul((1, 0, 0, 1, v[1], v[2]), n), (1, 0, 0, 1, -v[1], -v[2]))
        elif name == 'matrix' and len(v) == 6:
            n = tuple(v)
        else:
            continue
        m = mul(m, n)
    return m


# ----------------------------------------------------------------- SVG out
def to_svg(elements, meta, bounds=None, assets=None):
    assets = assets or {}
    if bounds is None:
        bounds = (0, 0, 1000, 700)
    x0, y0, w, h = bounds
    ET.register_namespace('', SVG_NS)
    root = ET.Element('svg', xmlns=SVG_NS, width=f'{w:.0f}', height=f'{h:.0f}', viewBox=f'{x0:.2f} {y0:.2f} {w:.2f} {h:.2f}')
    ET.SubElement(root, 'metadata').text = json.dumps(meta, ensure_ascii=False)
    for e in elements:
        attrs = {'id': e['id'], 'data-name': e['name'], 'data-role': e.get('role', ''), 'data-ref': str(e.get('data_ref', '')),
                 'transform': f"translate({e['x']:.2f} {e['y']:.2f}) rotate({e.get('angle', 0):.2f}) scale({e.get('scale', 1):.4f})",
                 'opacity': str(e.get('opacity', 1))}
        if not e.get('visible', True):
            attrs['style'] = 'display:none'
        g = ET.SubElement(root, 'g', attrs)
        stroke = e.get('color', '#000'); sw = str(e.get('width', 1)); fill = e.get('fill') or 'none'
        t = e['type']
        if t == 'rect':
            x, y, ww, hh = e['geometry']
            r = {'x': str(x), 'y': str(y), 'width': str(ww), 'height': str(hh), 'fill': fill, 'stroke': stroke, 'stroke-width': sw}
            if e.get('radius'):
                r['rx'] = r['ry'] = str(e['radius'])
            ET.SubElement(g, 'rect', r)
        elif t == 'ellipse':
            x, y, ww, hh = e['geometry']
            ET.SubElement(g, 'ellipse', {'cx': str(x + ww / 2), 'cy': str(y + hh / 2), 'rx': str(ww / 2), 'ry': str(hh / 2),
                                          'fill': fill, 'stroke': stroke, 'stroke-width': sw})
        elif t == 'line':
            x1, y1, x2, y2 = e['geometry']
            la = {'x1': str(x1), 'y1': str(y1), 'x2': str(x2), 'y2': str(y2), 'stroke': stroke, 'stroke-width': sw,
                  'stroke-linecap': 'butt' if e.get('dash') else 'round'}
            if e.get('dash'):
                la['stroke-dasharray'] = ' '.join(str(v) for v in e['dash'])
            ET.SubElement(g, 'line', la)
        elif t == 'path':
            ET.SubElement(g, 'path', {'d': e.get('d', ''), 'fill': fill, 'stroke': stroke if e.get('width', 1) else 'none', 'stroke-width': sw,
                                      'stroke-linecap': 'round', 'stroke-linejoin': 'round'})
        elif t == 'image':
            data = assets.get(e.get('asset'), '')
            x, y, ww, hh = e['geometry']
            ET.SubElement(g, 'image', {'x': str(x), 'y': str(y), 'width': str(ww), 'height': str(hh), 'href': data})
        else:
            size = e.get('font', 14)
            ta = {'x': '0', 'y': '0' if e.get('vcenter') else str(size), 'fill': stroke, 'font-family': e.get('family', 'Segoe UI'),
                  'font-size': str(size), 'font-weight': 'bold' if e.get('bold') else 'normal',
                  'font-style': 'italic' if e.get('italic') else 'normal'}
            if e.get('anchor', 'start') != 'start':
                ta['text-anchor'] = e['anchor']
            if e.get('vcenter'):
                ta['dominant-baseline'] = 'central'
            if e.get('halo') and e.get('halo_color'):  # contorno justo atrás das letras (pintado antes do preenchimento)
                ta.update({'stroke': e['halo_color'], 'stroke-width': str(round(2 * float(e['halo']), 2)), 'stroke-linejoin': 'round',
                           'paint-order': 'stroke', 'stroke-opacity': str(e.get('halo_opacity', 1))})
            ET.SubElement(g, 'text', ta).text = e.get('text', '')
    return ET.tostring(root, encoding='unicode', xml_declaration=False)


# ------------------------------------------------------------------ SVG in
def _style(el, inherited):
    st = dict(inherited)
    for k in ('fill', 'stroke', 'stroke-width', 'opacity', 'font-size', 'font-family', 'font-weight', 'font-style', 'fill-opacity', 'display'):
        if el.get(k) is not None:
            st[k] = el.get(k)
    for part in (el.get('style') or '').split(';'):
        if ':' in part:
            k, v = part.split(':', 1); st[k.strip()] = v.strip()
    return st


def _color(v, default=''):
    if not v or v == 'none':
        return ''
    if v.startswith('url('):
        return default
    m = re.fullmatch(r'rgb\(\s*([\d.]+)%?\s*,\s*([\d.]+)%?\s*,\s*([\d.]+)%?\s*\)', v)
    if m:
        vals = [float(x) for x in m.groups()]
        if '%' in v:
            vals = [x * 2.55 for x in vals]
        return '#%02x%02x%02x' % tuple(int(round(min(255, x))) for x in vals)
    return v


def _num(v, default=0.0):
    try:
        return float(re.findall(_NUM, str(v))[0])
    except Exception:
        return default


def from_svg(svg_text):
    """Recupera camadas reais de um SVG. Retorna (elementos, relatório)."""
    root = ET.fromstring(svg_text)
    tag = lambda el: el.tag.split('}')[-1]
    defs = {}
    for el in root.iter():
        if el.get('id'):
            defs[el.get('id')] = el
    report = dict(recovered={}, unsupported={}, glyph_text=0)
    els = []

    def emit(e):
        els.append(e); report['recovered'][e['type']] = report['recovered'].get(e['type'], 0) + 1

    def walk(el, m, st, in_defs=False):
        t = tag(el)
        if t in ('defs', 'symbol', 'clipPath', 'mask', 'metadata', 'title', 'desc', 'style', 'linearGradient', 'radialGradient', 'pattern', 'marker', 'filter'):
            return
        st = _style(el, st)
        if st.get('display') == 'none':
            return
        m = mul(m, parse_transform(el.get('transform')))
        stroke = _color(st.get('stroke'), '#000000'); fill = _color(st.get('fill', '#000000'), '#888888')
        sw = _num(st.get('stroke-width', 1), 1) * math.sqrt(abs(m[0] * m[3] - m[1] * m[2]) or 1)
        op = _num(st.get('opacity', 1), 1)
        name = el.get('id') or t
        if t in ('svg', 'g', 'a'):
            for c in el:
                walk(c, m, st)
            return
        if t == 'use':
            href = el.get('{http://www.w3.org/1999/xlink}href') or el.get('href') or ''
            target = defs.get(href.lstrip('#'))
            if target is not None:
                mm = mul(m, (1, 0, 0, 1, _num(el.get('x', 0)), _num(el.get('y', 0))))
                if 'glyph' in href:
                    report['glyph_text'] += 1
                for c in (list(target) if tag(target) in ('symbol', 'g') else [target]):
                    walk(c, mm, st)
            return
        if t == 'rect':
            x, y, w, h = (_num(el.get(k, 0)) for k in ('x', 'y', 'width', 'height'))
            if abs(m[1]) < 1e-9 and abs(m[2]) < 1e-9:
                (ax, ay), (bx, by) = apply(m, x, y), apply(m, x + w, y + h)
                emit(element('rect', name, geometry=[0, 0, abs(bx - ax), abs(by - ay)], x=min(ax, bx), y=min(ay, by),
                              color=stroke or fill, fill=fill, width=sw if stroke else 0, opacity=op, role='importado'))
            else:
                segs = transform_segs([('M', x, y), ('L', x + w, y), ('L', x + w, y + h), ('L', x, y + h), ('Z',)], m)
                emit(element('path', name, d=path_to_d(segs), color=stroke, fill=fill, width=sw if stroke else 0, opacity=op, role='importado'))
        elif t in ('circle', 'ellipse'):
            cx, cy = _num(el.get('cx', 0)), _num(el.get('cy', 0))
            rx = _num(el.get('r', el.get('rx', 0))); ry = _num(el.get('r', el.get('ry', rx)))
            (px, py) = apply(m, cx, cy); sx = math.hypot(m[0], m[1]); sy = math.hypot(m[2], m[3])
            emit(element('ellipse', name, geometry=[-rx * sx, -ry * sy, 2 * rx * sx, 2 * ry * sy], x=px, y=py,
                          color=stroke or fill, fill=fill, width=sw if stroke else 0, opacity=op, role='importado'))
        elif t == 'line':
            (x1, y1) = apply(m, _num(el.get('x1', 0)), _num(el.get('y1', 0)))
            (x2, y2) = apply(m, _num(el.get('x2', 0)), _num(el.get('y2', 0)))
            emit(element('line', name, geometry=[x1, y1, x2, y2], color=stroke or '#000000', width=sw, opacity=op, role='importado'))
        elif t in ('polyline', 'polygon', 'path'):
            if t == 'path':
                segs = parse_path(el.get('d', ''))
            else:
                pts = [float(v) for v in re.findall(_NUM, el.get('points', ''))]
                segs = [('M', pts[0], pts[1])] + [('L', pts[k], pts[k + 1]) for k in range(2, len(pts) - 1, 2)] if len(pts) >= 4 else []
                if t == 'polygon' and segs:
                    segs.append(('Z',))
            if segs:
                emit(element('path', name, d=path_to_d(transform_segs(segs, m)), color=stroke, fill=fill if t != 'polyline' else '',
                              width=sw if stroke else 0, opacity=op, role='importado'))
        elif t == 'text':
            content = ''.join(el.itertext()).strip()
            if content:
                x, y = _num(el.get('x', 0)), _num(el.get('y', 0))
                size = _num(st.get('font-size', 12), 12) * math.hypot(m[0], m[1])
                px, py = apply(m, x, y)
                anchor = el.get('text-anchor') or st.get('text-anchor') or 'start'
                vc = (el.get('dominant-baseline') or st.get('dominant-baseline')) in ('central', 'middle')
                emit(element('text', 'Texto: ' + content[:30], text=content, x=px, y=py if vc else py - size, font=round(size, 1),
                              anchor=anchor if anchor in ('start', 'middle', 'end') else 'start', vcenter=vc,
                              family=(st.get('font-family') or 'Segoe UI').split(',')[0].strip('\'" '),
                              bold=str(st.get('font-weight', '')) in ('bold', '700', '800', '900'),
                              italic=st.get('font-style') == 'italic', color=fill or '#000000', opacity=op, role='importado'))
        else:
            report['unsupported'][t] = report['unsupported'].get(t, 0) + 1

    vb = [float(v) for v in re.findall(_NUM, root.get('viewBox', ''))]
    base = (1, 0, 0, 1, -vb[0], -vb[1]) if len(vb) == 4 else (1, 0, 0, 1, 0, 0)
    for c in root:
        walk(c, base, {})
    return normalize(els), report


# ---------------------------------------------------- PNG externo (raster)
def image_asset(raw_bytes, mime='image/png'):
    data = 'data:' + mime + ';base64,' + base64.b64encode(raw_bytes).decode()
    return hashlib.sha1(raw_bytes).hexdigest()[:16], data


def _decode(raw):
    import cv2
    import numpy as np
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError('Não foi possível decodificar a imagem.')
    return img


def ocr_words(raw, min_score=0.20):
    """Palavras com caixa (geometria da imagem). Porta de ocr_png da origem."""
    from ingest import _ocr_engine
    img = _decode(raw)
    res = _ocr_engine()(img)
    payload = res[0] if isinstance(res, tuple) and not hasattr(res, 'boxes') else res
    if hasattr(payload, 'boxes'):
        boxes = list(getattr(payload, 'boxes', []) if getattr(payload, 'boxes', None) is not None else [])
        txts = list(getattr(payload, 'txts', []) or []); scores = list(getattr(payload, 'scores', []) or [])
    else:
        boxes, txts, scores = [], [], []
        for item in payload or []:
            if len(item) >= 3:
                boxes.append(item[0]); txts.append(item[1]); scores.append(item[2])
    words = []
    for box, t, sc in zip(boxes, txts, scores):
        t = ' '.join(str(t or '').split())
        if not t or not any(ch.isalnum() for ch in t) or float(sc or 0) < min_score:
            continue
        xs = [float(p[0]) for p in box]; ys = [float(p[1]) for p in box]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        if x1 - x0 < 3 or y1 - y0 < 3:
            continue
        words.append(dict(text=t, score=round(float(sc), 4), x=x0, y=y0, w=x1 - x0, h=y1 - y0))
    words.sort(key=lambda p: (p['y'], p['x']))
    return words


def _background(img, div=100):
    import numpy as np
    h, w = img.shape[:2]; strip = max(2, min(h, w) // div)
    border = np.concatenate([img[:strip].reshape(-1, 3), img[-strip:].reshape(-1, 3), img[:, :strip].reshape(-1, 3), img[:, -strip:].reshape(-1, 3)])
    return np.median(border, axis=0).astype(np.float32)


def reconstruct_connections(raw, words=()):
    """Conexões (similitude) como caminhos poligonais aproximados.
    Porta de detectar_tentaculos: máscara de tinta sem o miolo do texto OCR,
    componentes conexos alongados, contorno simplificado."""
    import cv2
    import numpy as np
    img = _decode(raw); h, w = img.shape[:2]
    bg = _background(img)
    diff = np.max(np.abs(img.astype(np.float32) - bg[None, None, :]), axis=2)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY); bgg = float(np.mean(bg))

    def ink(relaxed):
        mask = ((diff >= (10 if relaxed else 16)) | (gray.astype(np.float32) <= bgg - (7 if relaxed else 12))).astype(np.uint8) * 255
        for wb in words:
            ix = int(round(wb['w'] * .04)); iy = int(round(wb['h'] * .08))
            x0, y0 = int(wb['x']) + ix, int(wb['y']) + iy
            x1, y1 = int(wb['x'] + wb['w']) - ix, int(wb['y'] + wb['h']) - iy
            if x1 > x0 and y1 > y0:
                cv2.rectangle(mask, (max(0, x0), max(0, y0)), (min(w - 1, x1), min(h - 1, y1)), 0, -1)
        return cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))

    def extract(mask):
        n, labels, stats, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8), 8)
        found = []; min_px = max(8, int(w * h * 0.000002))
        for i in range(1, n):
            area = int(stats[i, cv2.CC_STAT_AREA]); ww = int(stats[i, cv2.CC_STAT_WIDTH]); hh = int(stats[i, cv2.CC_STAT_HEIGHT])
            if area < min_px or max(ww, hh) < 8:
                continue
            long_side, short = max(ww, hh), max(1, min(ww, hh)); elong = long_side / short; fill = area / float(max(1, ww * hh))
            if (long_side < 15 and elong < 1.8) or (fill > 0.58 and elong < 2.0):
                continue
            comp = (labels == i).astype(np.uint8) * 255
            cs, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            if not cs:
                continue
            c = max(cs, key=len); per = max(1.0, cv2.arcLength(c, True))
            ap = cv2.approxPolyDP(c, max(0.6, 0.0025 * per), True).reshape(-1, 2)
            found.append(dict(points=ap.astype(float).tolist(), confidence='alta' if elong >= 1.35 and fill <= 0.35 else 'revisar'))
        return found
    items = extract(ink(False)) or extract(ink(True))
    return items, (w, h)


def reconstruct_chd(raw, words=()):
    """Barras e conexões ortogonais de dendrogramas (porta de detectar_chd)."""
    import cv2
    import numpy as np
    img = _decode(raw); h, w = img.shape[:2]
    bg = _background(img, 120)
    mask = (np.max(np.abs(img.astype(np.float32) - bg[None, None, :]), axis=2) > 18).astype(np.uint8) * 255
    for wb in words:
        ix = max(1, int(wb['w'] * .04)); iy = max(1, int(wb['h'] * .08))
        cv2.rectangle(mask, (max(0, int(wb['x']) + ix), max(0, int(wb['y']) + iy)), (min(w - 1, int(wb['x'] + wb['w']) - ix), min(h - 1, int(wb['y'] + wb['h']) - iy)), 0, -1)
    n, labels, stats, _ = cv2.connectedComponentsWithStats((mask > 0).astype(np.uint8), 8)
    bars = []
    for i in range(1, n):
        x, y, ww, hh, area = [int(v) for v in stats[i]]
        if area < 20 or ww < 4 or hh < 4:
            continue
        if area / float(max(1, ww * hh)) >= .45 and (ww >= 12 or hh >= 12) and min(ww, hh) >= 5:
            b, g, r = [int(v) for v in np.median(img[y:y + hh, x:x + ww].reshape(-1, 3), axis=0)]
            bars.append(dict(x=x, y=y, w=ww, h=hh, color='#%02x%02x%02x' % (r, g, b)))
    lm = mask.copy()
    for b in bars:
        cv2.rectangle(lm, (max(0, b['x'] - 1), max(0, b['y'] - 1)), (min(w - 1, b['x'] + b['w'] + 1), min(h - 1, b['y'] + b['h'] + 1)), 0, -1)
    edges = cv2.Canny(lm, 30, 100); ml = max(8, int(min(w, h) * .018))
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=max(10, ml // 2), minLineLength=ml, maxLineGap=max(3, int(min(w, h) * .008)))
    conns = []; seen = set()
    if lines is not None:
        for q in np.asarray(lines).reshape(-1, 4):
            x1, y1, x2, y2 = [int(v) for v in q]; dx, dy = abs(x2 - x1), abs(y2 - y1)
            if not (dx >= 3 * max(1, dy) or dy >= 3 * max(1, dx)):
                continue
            if dx >= dy: y1 = y2 = int(round((y1 + y2) / 2))
            else: x1 = x2 = int(round((x1 + x2) / 2))
            key = tuple(round(v / 3) * 3 for v in (x1, y1, x2, y2))
            if key not in seen:
                seen.add(key); conns.append(dict(x1=x1, y1=y1, x2=x2, y2=y2))
    return bars, conns, (w, h)


def raster_layers(raw, asset_id, size, words=(), connections=(), bars=(), chd_lines=()):
    """Monta camadas: imagem-base bloqueada + reconstruções marcadas."""
    w, h = size
    els = [element('image', 'Imagem importada (base, bloqueada)', geometry=[0, 0, w, h], asset=asset_id, locked=True, role='base-raster')]
    for k, c in enumerate(connections, 1):
        pts = c['points']
        d = 'M ' + ' L '.join(f'{x:.1f} {y:.1f}' for x, y in pts) + ' Z'
        els.append(element('path', f'Conexão reconstruída {k} ({c["confidence"]})', d=d, color='', fill='#7a8f9c', width=0, role='reconstruído'))
    for k, b in enumerate(bars, 1):
        els.append(element('rect', f'Barra reconstruída {k}', geometry=[0, 0, b['w'], b['h']], x=b['x'], y=b['y'], color=b['color'], fill=b['color'], role='reconstruído'))
    for k, ln in enumerate(chd_lines, 1):
        els.append(element('line', f'Ligação reconstruída {k}', geometry=[ln['x1'], ln['y1'], ln['x2'], ln['y2']], width=2, color='#555555', role='reconstruído'))
    for k, wd in enumerate(words, 1):
        els.append(element('text', f'OCR: {wd["text"][:30]}', text=wd['text'], x=wd['x'], y=wd['y'] - wd['h'] * 0.15, font=max(6, round(wd['h'] * 0.8, 1)),
                           color='#111111', role='reconstruído-ocr', data_ref=f'confiança OCR {wd["score"]}'))
    return normalize(els)


def clone(elements):
    return copy.deepcopy(elements)
