"""Editor de gráficos vetoriais em camadas.

Separação de responsabilidades:
* configuração analítica — pertence à execução (somente leitura aqui);
* renderização — paleta/título gerados pelo construtor do gráfico;
* edição manual — alterações de apresentação, guardadas em ``edited``;
  ``original`` nunca é modificado. Mover uma barra ou nó não altera os dados.
"""
import base64
import copy
import json
import math
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QRectF, QPointF, QByteArray, QSizeF, QMarginsF
from PySide6.QtGui import (QFontMetricsF, QColor, QPen, QBrush, QFont, QPainter, QImage, QPainterPath, QPainterPathStroker, QPixmap, QPageSize, QTransform)
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QGraphicsScene,
                               QGraphicsView, QGraphicsItem, QGraphicsSimpleTextItem, QTreeWidget, QTreeWidgetItem, QMessageBox, QFileDialog, QColorDialog,
                               QDoubleSpinBox, QSpinBox, QLineEdit, QCheckBox, QFontComboBox, QFormLayout, QGroupBox, QInputDialog,
                               QDialog, QDialogButtonBox, QToolButton, QSizePolicy, QPlainTextEdit, QScrollArea)

import graphics as G
from core import NOTICE, now

FONT_FALLBACK = 'Segoe UI'


def make_path(d):
    path = QPainterPath()
    for s in G.parse_path(d):
        if s[0] == 'M': path.moveTo(s[1], s[2])
        elif s[0] == 'L': path.lineTo(s[1], s[2])
        elif s[0] == 'C': path.cubicTo(s[1], s[2], s[3], s[4], s[5], s[6])
        elif s[0] == 'Q': path.quadTo(s[1], s[2], s[3], s[4])
        elif s[0] == 'Z': path.closeSubpath()
    return path


def make_graphics_item(scene, e, assets=None, enabled=False):
    """Item do Qt para uma camada (usado pelo editor e pelas miniaturas dos modelos)."""
    t = e['type']; color = QColor(e.get('color') or '#000000'); fill = QColor(e['fill']) if e.get('fill') else None
    pen = QPen(color, float(e.get('width', 1))) if e.get('width', 1) and e.get('color') else QPen(Qt.NoPen)
    if pen.style() != Qt.NoPen:
        pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
    if t == 'rect':
        x, y, w, h = e['geometry']; item = scene.addRect(x, y, w, h, pen, QBrush(fill) if fill else QBrush(Qt.NoBrush))
    elif t == 'ellipse':
        x, y, w, h = e['geometry']; item = scene.addEllipse(x, y, w, h, pen, QBrush(fill) if fill else QBrush(Qt.NoBrush))
    elif t == 'line':
        p = QPen(color, float(e.get('width', 2)))
        if e.get('dash'):
            p.setCapStyle(Qt.FlatCap); w = max(float(e.get('width', 1)), 0.1); p.setDashPattern([v / w for v in e['dash']])
        else:
            p.setCapStyle(Qt.RoundCap)
        item = scene.addLine(*e['geometry'], p)
    elif t == 'path':
        item = scene.addPath(make_path(e.get('d', '')), pen, QBrush(fill) if fill else QBrush(Qt.NoBrush))
    elif t == 'image':
        data = (assets or {}).get(e.get('asset'), '')
        pm = QPixmap(); pm.loadFromData(QByteArray(base64.b64decode(data.split(',', 1)[1])) if ',' in data else QByteArray())
        item = scene.addPixmap(pm)
    else:
        f = QFont(e.get('family') or FONT_FALLBACK)
        f.setPixelSize(max(1, int(round(float(e.get('font', 14)))))); f.setBold(bool(e.get('bold'))); f.setItalic(bool(e.get('italic')))
        if e.get('halo') and e.get('halo_color'):
            hc = QColor(e['halo_color']); hc.setAlphaF(max(0.0, min(1.0, float(e.get('halo_opacity', 1)))))
            item = HaloText(e.get('text', ''), f, color, e['halo'], hc); scene.addItem(item)
        else:
            item = scene.addSimpleText(e.get('text', ''), f); item.setBrush(QBrush(color))
        br = QGraphicsSimpleTextItem.boundingRect(item); anchor = e.get('anchor', 'start')
        dx = -br.width() if anchor == 'end' else (-br.width() / 2 if anchor == 'middle' else 0)
        dy = -br.height() / 2 if e.get('vcenter') else 0
        if dx or dy:  # o ponto (x, y) da camada continua sendo o ponto de ancoragem
            # o Qt aplica rotação/escala antes da transformação-base: o deslocamento precisa girar junto
            a = math.radians(float(e.get('angle', 0))); k = float(e.get('scale', 1))
            item.setTransform(QTransform.fromTranslate(k * (dx * math.cos(a) - dy * math.sin(a)), k * (dx * math.sin(a) + dy * math.cos(a))))
    item.setPos(e.get('x', 0), e.get('y', 0)); item.setScale(e.get('scale', 1)); item.setRotation(e.get('angle', 0))
    item.setOpacity(float(e.get('opacity', 1))); item.setVisible(bool(e.get('visible', True)))
    item.setFlag(QGraphicsItem.ItemIsSelectable, enabled and not e.get('locked'))
    item.setFlag(QGraphicsItem.ItemIsMovable, enabled and not e.get('locked'))
    item.setData(0, e['id'])
    return item


class HaloText(QGraphicsSimpleTextItem):
    """Texto com contorno (halo) da cor do fundo desenhado por trás das letras: esconde só o pedaço das
    linhas que encosta nas letras, em vez de um retângulo inteiro."""

    def __init__(self, text, font, color, halo, halo_color):
        super().__init__(text); self.setFont(font); self.setBrush(QBrush(color)); self.halo = float(halo); self.halo_color = halo_color
        self.outline = None
        if self.halo > 0:
            fm = QFontMetricsF(font); path = QPainterPath()
            for i, line in enumerate(text.split(chr(10))):
                path.addText(0, fm.ascent() + i * fm.lineSpacing(), font, line)
            st = QPainterPathStroker(); st.setWidth(2 * self.halo); st.setJoinStyle(Qt.RoundJoin); st.setCapStyle(Qt.RoundCap)
            self.outline = st.createStroke(path)

    def boundingRect(self):
        h = self.halo + 1; return super().boundingRect().adjusted(-h, -h, h, h)

    def shape(self):
        p = QPainterPath(); p.addRect(self.boundingRect()); return p

    def paint(self, painter, option, widget=None):
        if self.outline is not None:
            painter.save(); painter.setRenderHint(QPainter.Antialiasing); painter.fillPath(self.outline, self.halo_color); painter.restore()
        super().paint(painter, option, widget)


_MEASURE_CACHE = {}


def measure_text(text, size, bold=False, family=FONT_FALLBACK):
    """Largura real do texto (métrica da fonte), usada pelos modelos para margens e anti-sobreposição."""
    key = (text, round(float(size), 1), bool(bold), family)
    if key not in _MEASURE_CACHE:
        from PySide6.QtGui import QFontMetricsF
        f = QFont(family or FONT_FALLBACK); f.setPixelSize(max(1, int(round(float(size))))); f.setBold(bool(bold))
        _MEASURE_CACHE[key] = QFontMetricsF(f).horizontalAdvance(text)
    return _MEASURE_CACHE[key]


def hook_measure():
    import chart_styles
    chart_styles.MEASURE = measure_text


def chart_bounds(elements, scene):
    """Área exportada: o fundo do gráfico, se houver; senão, tudo o que foi desenhado com uma margem."""
    bg = next((e for e in elements if e.get('role') == 'background' and e.get('visible', True) and e['type'] == 'rect'), None)
    if bg:
        x, y, w, h = bg['geometry']; return (bg['x'] + x, bg['y'] + y, w, h)
    r = scene.itemsBoundingRect().adjusted(-15, -15, 15, 15)
    return (r.x(), r.y(), r.width(), r.height())


def render_elements(elements, width, assets=None, transparent=False):
    """Desenha camadas numa imagem (miniaturas e prévia dos modelos)."""
    hook_measure(); scene = QGraphicsScene()
    for i, e in enumerate(elements):
        make_graphics_item(scene, e, assets).setZValue(i)
    x, y, w, h = chart_bounds(elements, scene)
    height = max(1, int(round(width * h / max(w, 1))))
    image = QImage(width, height, QImage.Format_ARGB32_Premultiplied); image.fill(Qt.transparent if transparent else Qt.white)
    painter = QPainter(image); painter.setRenderHint(QPainter.Antialiasing); painter.setRenderHint(QPainter.TextAntialiasing)
    scene.render(painter, QRectF(0, 0, width, height), QRectF(x, y, w, h)); painter.end()
    return image


class Canvas(QGraphicsView):
    """Área de desenho: página branca sobre fundo cinza (como no Inkscape), zoom e ferramentas."""
    zoomed = Signal(float)
    moved = Signal(float, float)

    def __init__(self, editor):
        super().__init__(editor.scene); self.editor = editor; self.tool = 'select'; self.drag = None; self.pan = None; self.temp = None
        self.before = None; self.auto_fit = True
        self.handle_mode = 'scale'; self.xform = None; self.press_sel = None  # alças da seleção (como no Inkscape)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setRenderHint(QPainter.Antialiasing); self.setRenderHint(QPainter.TextAntialiasing)
        self.setDragMode(QGraphicsView.RubberBandDrag); self.setBackgroundBrush(QColor('#D5DBE1'))
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse); self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setMouseTracking(True); self.setFocusPolicy(Qt.StrongFocus)

    # ------------------------------------------------------------ zoom
    def zoom(self):
        return self.transform().m11()

    def fit(self):
        r = self.editor.page_rect()
        self.fitInView(r.adjusted(-24, -24, 24, 24), Qt.KeepAspectRatio); self.auto_fit = True; self.zoomed.emit(self.zoom())

    def set_zoom(self, z):
        z = max(0.05, min(32.0, z)); self.resetTransform(); self.scale(z, z); self.auto_fit = False; self.zoomed.emit(self.zoom())

    def zoom_by(self, f):
        z = self.zoom() * f
        if 0.05 <= z <= 32:
            self.scale(f, f)
        self.auto_fit = False; self.zoomed.emit(self.zoom())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.auto_fit:
            self.fit()

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            self.zoom_by(1.15 if event.angleDelta().y() > 0 else 1 / 1.15); event.accept(); return
        super().wheelEvent(event)

    def drawBackground(self, painter, rect):
        super().drawBackground(painter, rect)
        page = self.editor.page_rect()
        if page.isEmpty():
            return
        painter.save(); painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 40)); painter.drawRect(page.translated(3, 4))  # sombra da página
        painter.setBrush(QColor('#FFFFFF')); painter.drawRect(page); painter.restore()

    # ------------------------------------------------- alças da seleção
    HANDLE = 10  # tamanho das alças na tela (pixels)

    def handles(self):
        """Alças da seleção: [(ponto da alça, ponto fixo)]. Para redimensionar, o ponto fixo é o canto oposto;
        para girar, o centro da seleção."""
        if self.tool != 'select' or not self.editor.enabled:
            return []
        r = self.editor.selection_rect()
        if r is None:
            return []
        pad = 7 / max(self.zoom(), 1e-6); r = r.adjusted(-pad, -pad, pad, pad); c = r.center()
        corners = [(r.topLeft(), r.bottomRight()), (r.topRight(), r.bottomLeft()), (r.bottomRight(), r.topLeft()), (r.bottomLeft(), r.topRight())]
        return [(p, c if self.handle_mode == 'rotate' else a) for p, a in corners]

    def handle_at(self, p):
        tol = self.HANDLE / max(self.zoom(), 1e-6)
        for hp, anchor in self.handles():
            if abs(hp.x() - p.x()) <= tol and abs(hp.y() - p.y()) <= tol:
                return hp, anchor
        return None

    def drawForeground(self, painter, rect):
        super().drawForeground(painter, rect)
        hs = self.handles()
        if not hs:
            return
        z = max(self.zoom(), 1e-6); s = self.HANDLE / z; r = QRectF(hs[0][0], hs[2][0]).normalized()
        painter.save(); painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor('#2F6FC4'), 0); pen.setStyle(Qt.DashLine); painter.setPen(pen); painter.setBrush(Qt.NoBrush); painter.drawRect(r)
        pen = QPen(QColor('#1E2330'), 1.2 / z); painter.setPen(pen)
        for hp, _ in hs:
            if self.handle_mode == 'rotate':  # alça de girar: círculo com uma seta curva
                painter.setBrush(QColor('#FFFFFF')); painter.drawEllipse(hp, s * 0.55, s * 0.55)
                painter.setBrush(Qt.NoBrush); painter.drawArc(QRectF(hp.x() - s * 0.3, hp.y() - s * 0.3, s * 0.6, s * 0.6), 30 * 16, 260 * 16)
            else:
                painter.setBrush(QColor('#4889DF')); painter.drawRect(QRectF(hp.x() - s / 2, hp.y() - s / 2, s, s))
        if self.handle_mode == 'rotate':
            c = r.center(); painter.drawLine(QPointF(c.x() - s * 0.6, c.y()), QPointF(c.x() + s * 0.6, c.y()))
            painter.drawLine(QPointF(c.x(), c.y() - s * 0.6), QPointF(c.x(), c.y() + s * 0.6))
        painter.restore()

    def mouseDoubleClickEvent(self, event):
        """Duplo clique num texto: reescrever o que está escrito."""
        item = self.itemAt(event.position().toPoint())
        if self.tool == 'select' and self.editor.enabled and item is not None and item in self.editor.items:
            i = self.editor.items.index(item)
            if self.editor.elements[i]['type'] == 'text' and not self.editor.elements[i].get('locked'):
                self.editor.edit_text(i); event.accept(); return
        super().mouseDoubleClickEvent(event)

    def set_handle_mode(self, mode):
        self.handle_mode = mode; self.viewport().update()
        b = self.editor.q_rotate; b.blockSignals(True); b.setChecked(mode == 'rotate'); b.blockSignals(False)
        self.editor.mode_changed()

    # ------------------------------------------------------- ferramentas
    def set_tool(self, tool):
        self.tool = tool
        self.setDragMode(QGraphicsView.RubberBandDrag if tool == 'select' else QGraphicsView.NoDrag)
        cursors = {'select': Qt.ArrowCursor, 'hand': Qt.OpenHandCursor, 'zoom': Qt.CrossCursor, 'text': Qt.IBeamCursor}
        self.viewport().setCursor(cursors.get(tool, Qt.CrossCursor))

    def mousePressEvent(self, event):
        p = self.mapToScene(event.position().toPoint())
        if event.button() == Qt.MiddleButton or (self.tool == 'hand' and event.button() == Qt.LeftButton):
            self.pan = event.position(); self.viewport().setCursor(Qt.ClosedHandCursor); event.accept(); return
        if self.tool == 'zoom' and event.button() in (Qt.LeftButton, Qt.RightButton):
            out = event.button() == Qt.RightButton or bool(event.modifiers() & (Qt.ShiftModifier | Qt.AltModifier))
            self.zoom_by(1 / 1.4 if out else 1.4); self.centerOn(p); event.accept(); return
        if self.tool in ('text', 'rect', 'ellipse', 'line') and event.button() == Qt.LeftButton:
            if not self.editor.enabled and not self.editor.enable():
                return
            if self.tool == 'text':
                self.editor.add_text(p); return
            self.drag = p; pen = QPen(QColor('#4889DF'), 0); pen.setStyle(Qt.DashLine)
            self.temp = (self.editor.scene.addLine(p.x(), p.y(), p.x(), p.y(), pen) if self.tool == 'line' else
                         self.editor.scene.addRect(QRectF(p, p), pen) if self.tool == 'rect' else self.editor.scene.addEllipse(QRectF(p, p), pen))
            self.temp.setZValue(1e9); event.accept(); return
        if self.tool == 'select' and event.button() == Qt.LeftButton and self.editor.enabled:
            hit = self.handle_at(p)
            if hit:  # arrastar uma alça: redimensiona ou gira a seleção inteira
                self.xform = dict(mode=self.handle_mode, p0=p, anchor=hit[1], states=self.editor.begin_transform(), before=self.editor.snapshot())
                event.accept(); return
            under = self.itemAt(event.position().toPoint())
            self.press_sel = event.position() if under is not None and under.isSelected() else None
        self.before = self.editor.snapshot(); super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        p = self.mapToScene(event.position().toPoint()); self.moved.emit(p.x(), p.y())
        if self.xform is not None:
            x = self.xform; a = x['anchor']; p0 = x['p0']
            if x['mode'] == 'rotate':
                d = math.degrees(math.atan2(p.y() - a.y(), p.x() - a.x()) - math.atan2(p0.y() - a.y(), p0.x() - a.x()))
                if event.modifiers() & Qt.ControlModifier:  # Ctrl: de 15 em 15 graus, como no Inkscape
                    d = round(d / 15) * 15
                self.editor.apply_transform(x['states'], 'rotate', d, a)
            else:
                d0 = math.hypot(p0.x() - a.x(), p0.y() - a.y()) or 1.0
                self.editor.apply_transform(x['states'], 'scale', max(0.02, math.hypot(p.x() - a.x(), p.y() - a.y()) / d0), a)
            return
        if self.tool == 'select' and self.editor.enabled and not event.buttons():
            hit = self.handle_at(p)
            if hit:
                diag = (hit[0].x() - hit[1].x()) * (hit[0].y() - hit[1].y()) > 0
                self.viewport().setCursor(Qt.CrossCursor if self.handle_mode == 'rotate' else (Qt.SizeFDiagCursor if diag else Qt.SizeBDiagCursor))
            else:
                self.viewport().setCursor(Qt.ArrowCursor)
        if self.pan is not None:
            d = event.position() - self.pan; self.pan = event.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(d.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(d.y())); return
        if self.drag is not None and self.temp is not None:
            if self.tool == 'line':
                self.temp.setLine(self.drag.x(), self.drag.y(), p.x(), p.y())
            else:
                self.temp.setRect(QRectF(self.drag, p).normalized())
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.xform is not None:
            x = self.xform; self.xform = None
            self.editor.finish_transform(x['before'], 'Girar elementos' if x['mode'] == 'rotate' else 'Redimensionar elementos')
            return
        if self.pan is not None:
            self.pan = None; self.set_tool(self.tool); return
        if self.drag is not None:
            p0, p1 = self.drag, self.mapToScene(event.position().toPoint()); self.drag = None
            if self.temp is not None:
                self.editor.scene.removeItem(self.temp); self.temp = None
            self.editor.add_shape(self.tool, p0, p1); return
        super().mouseReleaseEvent(event)
        moved = self.editor.enabled and self.before is not None and self.before != self.editor.snapshot()
        if moved:
            self.editor.record(self.before, 'Mover elementos vetoriais')
        self.before = None; self.press_sel = None; self.viewport().update()


class ChartEditor(QWidget):
    """Motor do editor de gráficos: desenho, seleção, histórico e exportação.

    A área de desenho fica neste widget; os painéis (camadas, propriedades, informações) são criados aqui e
    encaixados pela janela do editor (``editor_window.EditorWindow``), no estilo dos programas de desenho.
    """
    loaded = Signal()
    edited = Signal()
    selection = Signal(int)

    def __init__(self, window):
        hook_measure(); super().__init__(); self.window = window; self.chart = None; self.enabled = False; self.host = None
        self.undo = []; self.redo = []; self.items = []; self.syncing = False; self.elements = []; self.tools = []
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        self.banner = QLabel('Escolha um gráfico na tela Gráficos ou importe um resultado externo.'); self.banner.setObjectName('Muted')
        self.banner.setWordWrap(True); self.banner.setContentsMargins(10, 5, 10, 5); lay.addWidget(self.banner)
        self.state = QLabel(); self.state.setObjectName('Badge')
        self.scene = QGraphicsScene(); self.scene.setSceneRect(0, 0, 1000, 700)
        self.view = Canvas(self); lay.addWidget(self.view, 1); self.view.setMinimumWidth(320)
        # painel Camadas
        self.layers_panel = QWidget(); sl = QVBoxLayout(self.layers_panel); sl.setContentsMargins(6, 6, 6, 6)
        self.find = QLineEdit(); self.find.setPlaceholderText('Localizar camada…'); self.find.textChanged.connect(self.filter_layers); sl.addWidget(self.find)
        self.layers = QTreeWidget(); self.layers.setHeaderLabels(['Camada', 'Visível', 'Bloq.']); self.layers.setColumnWidth(0, 200)
        self.layers.setColumnWidth(1, 55); self.layers.setSelectionMode(QTreeWidget.ExtendedSelection); self.layers.setRootIsDecorated(False)
        self.layers.itemSelectionChanged.connect(self.list_selected); self.layers.itemChanged.connect(self.layer_changed)
        self.layers.itemDoubleClicked.connect(self.layer_double); self.layers.setMinimumHeight(90); sl.addWidget(self.layers, 1)
        tip = QLabel('Duplo clique renomeia • caixas: mostrar/ocultar e bloquear'); tip.setObjectName('Muted'); tip.setWordWrap(True); sl.addWidget(tip)
        # painel Propriedades
        self.props_panel = QWidget(); pl = QVBoxLayout(self.props_panel); pl.setContentsMargins(6, 6, 6, 6)
        self.no_sel = QLabel('Habilite a edição e selecione camadas no desenho ou na lista de camadas para ver as propriedades adequadas ao tipo de objeto.')
        self.no_sel.setWordWrap(True); self.no_sel.setObjectName('Muted'); pl.addWidget(self.no_sel)
        self.props = QGroupBox('Propriedades da seleção'); pf = QFormLayout(self.props); pf.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.props_scroll = QScrollArea(); self.props_scroll.setWidgetResizable(True); self.props_scroll.setMinimumHeight(60)
        self.props_scroll.setWidget(self.props); pl.addWidget(self.props_scroll, 1)
        self.p_x = QDoubleSpinBox(); self.p_x.setRange(-100000, 100000); self.p_x.setDecimals(1)
        self.p_y = QDoubleSpinBox(); self.p_y.setRange(-100000, 100000); self.p_y.setDecimals(1)
        self.p_text = QLineEdit(); self.p_font = QFontComboBox(); self.p_size = QDoubleSpinBox(); self.p_size.setRange(1, 300)
        self.p_bold = QCheckBox('Negrito'); self.p_italic = QCheckBox('Itálico')
        self.p_halo = QDoubleSpinBox(); self.p_halo.setRange(0, 20); self.p_halo.setSingleStep(0.5)
        self.p_halo.setToolTip('Contorno da cor do fundo em volta das letras: esconde as linhas que passam por baixo (0 = sem contorno)')
        self.p_width = QDoubleSpinBox(); self.p_width.setRange(0, 80); self.p_width.setSingleStep(0.5)
        self.p_opacity = QSpinBox(); self.p_opacity.setRange(0, 100); self.p_opacity.setSuffix(' %')
        self.p_scale = QDoubleSpinBox(); self.p_scale.setRange(0.05, 20); self.p_scale.setSingleStep(0.1)
        self.p_angle = QDoubleSpinBox(); self.p_angle.setRange(-360, 360)
        self.p_color = QPushButton('Cor do traço/texto…'); self.p_fill = QPushButton('Cor de preenchimento…')
        self.p_halo_color = QPushButton('Cor do contorno das letras…')
        self.p_color.clicked.connect(lambda: self.color('color')); self.p_fill.clicked.connect(lambda: self.color('fill'))
        self.p_halo_color.clicked.connect(lambda: self.color('halo_color'))
        self.rows_widgets = {}
        for label, w, key in [('X', self.p_x, 'x'), ('Y', self.p_y, 'y'), ('Texto', self.p_text, 'text'), ('Fonte', self.p_font, 'family'),
                              ('Tamanho', self.p_size, 'font'), ('', self.p_bold, 'bold'), ('', self.p_italic, 'italic'),
                              ('Contorno das letras', self.p_halo, 'halo'), ('', self.p_halo_color, 'halo_color'), ('Espessura', self.p_width, 'width'),
                              ('Opacidade', self.p_opacity, 'opacity'), ('Escala', self.p_scale, 'scale'), ('Rotação', self.p_angle, 'angle'),
                              ('', self.p_color, 'color'), ('', self.p_fill, 'fill')]:
            pf.addRow(label, w); self.rows_widgets[key] = w
        self.apply_btn = QPushButton('Aplicar propriedades'); self.apply_btn.setObjectName('Primary'); self.apply_btn.clicked.connect(self.properties)
        pf.addRow(self.apply_btn)
        # barra da seleção (fica no alto da janela do editor, como a barra de controles do Inkscape)
        self.quick = QWidget(); ql = QHBoxLayout(self.quick); ql.setContentsMargins(6, 2, 6, 2); ql.setSpacing(6)
        self.q_hint = QLabel(); self.q_hint.setObjectName('Muted')
        # a dica não pode mexer na largura da barra: com a janela estreita, isso fazia a barra se remontar sem parar (travava)
        self.q_hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred); self.q_hint.setMinimumWidth(0)
        self.q_font = QFontComboBox(); self.q_font.setMaximumWidth(190); self.q_font.setToolTip('Fonte do texto selecionado')
        self.q_size = QDoubleSpinBox(); self.q_size.setRange(1, 400); self.q_size.setDecimals(1); self.q_size.setSuffix(' pt')
        self.q_size.setToolTip('Tamanho da fonte do texto selecionado (também dá para arrastar as alças do canto)')
        self.q_smaller = QPushButton(); self.q_smaller.setMaximumWidth(40); self.q_smaller.setText('A−'); self.q_smaller.setToolTip('Diminuir a fonte (10%)')
        self.q_bigger = QPushButton(); self.q_bigger.setMaximumWidth(40); self.q_bigger.setText('A+'); self.q_bigger.setToolTip('Aumentar a fonte (10%)')
        self.q_bold = QPushButton(); self.q_bold.setMaximumWidth(40); self.q_bold.setText('N'); self.q_bold.setCheckable(True); self.q_bold.setToolTip('Negrito')
        self.q_italic = QPushButton(); self.q_italic.setMaximumWidth(40); self.q_italic.setText('I'); self.q_italic.setCheckable(True); self.q_italic.setToolTip('Itálico')
        f = self.q_bold.font(); f.setBold(True); self.q_bold.setFont(f); f = self.q_italic.font(); f.setItalic(True); self.q_italic.setFont(f)
        self.q_color = QPushButton('Cor'); self.q_color.setToolTip('Cor do texto ou do traço da seleção')
        self.q_fill = QPushButton('Preenchimento'); self.q_fill.setToolTip('Cor de preenchimento (caixas, barras, círculos, formas)')
        self.q_angle = QDoubleSpinBox(); self.q_angle.setRange(-360, 360); self.q_angle.setDecimals(1); self.q_angle.setSuffix('°')
        self.q_angle.setToolTip('Rotação da seleção (também dá para clicar de novo na seleção e arrastar as alças de girar)')
        self.q_text_w = []
        for lab, w in (('Fonte', self.q_font), ('Tamanho', self.q_size)):
            l = QLabel(lab); ql.addWidget(l); ql.addWidget(w); self.q_text_w += [l, w]
        for w in (self.q_smaller, self.q_bigger, self.q_bold, self.q_italic):
            ql.addWidget(w); self.q_text_w.append(w)
        self.q_rotate = QPushButton('⟳ Girar'); self.q_rotate.setCheckable(True)
        self.q_rotate.setToolTip('Liga as alças de girar (desligado: alças de aumentar e diminuir)')
        self.q_rotate.toggled.connect(lambda on: self.view.set_handle_mode('rotate' if on else 'scale'))
        ql.addWidget(self.q_rotate); ql.addWidget(self.q_color); ql.addWidget(self.q_fill); l = QLabel('Rotação'); ql.addWidget(l); ql.addWidget(self.q_angle)
        ql.addWidget(self.q_hint, 1); self.q_loading = False
        self.q_font.currentFontChanged.connect(lambda f: self.quick_set(lambda e: e.update(family=f.family()), 'Alterar fonte', text_only=True))
        self.q_size.editingFinished.connect(lambda: self.quick_set(lambda e: e.update(font=round(self.q_size.value(), 1)), 'Alterar tamanho da fonte', text_only=True))
        self.q_smaller.clicked.connect(lambda: self.font_step(1 / 1.1)); self.q_bigger.clicked.connect(lambda: self.font_step(1.1))
        self.q_bold.toggled.connect(lambda b: self.quick_set(lambda e: e.update(bold=b), 'Negrito', text_only=True))
        self.q_italic.toggled.connect(lambda b: self.quick_set(lambda e: e.update(italic=b), 'Itálico', text_only=True))
        self.q_color.clicked.connect(lambda: self.color('color')); self.q_fill.clicked.connect(lambda: self.color('fill'))
        self.q_angle.editingFinished.connect(self.quick_angle)
        # fixa no alto da área de desenho (como barra móvel, conflitava com a disposição salva dos painéis e travava a janela)
        self.quick.setObjectName('BarraSelecao'); self.layout().insertWidget(0, self.quick)
        # painel Sobre
        self.info = QPlainTextEdit(); self.info.setReadOnly(True); self.info.setMinimumHeight(40)
        self.scene.selectionChanged.connect(self.scene_selected)
        self.update_controls()

    def page_rect(self):
        """Área da página (o fundo do gráfico) no desenho."""
        if not self.elements:
            return QRectF(0, 0, 1000, 700)
        x, y, w, h = chart_bounds([e for e in self.elements if e.get('visible', True)], self.scene)
        return QRectF(x, y, w, h)

    # -------------------------------------------------------- carregamento
    def charts(self):
        return self.window.project.data['charts']

    def load(self, chart):
        chart['original'] = G.normalize(chart['original']); chart['edited'] = G.normalize(chart['edited'])
        self.chart = chart; self.enabled = False; self.undo = []; self.redo = []; self.view.auto_fit = True
        self.draw(chart['edited'])
        self.info.setPlainText(self.describe(chart)); self.loaded.emit()

    def describe(self, chart):
        """Resumo legível de onde o gráfico veio (em vez de um bloco técnico)."""
        from core import local_time
        an = next((a for a in self.window.project.data['analyses'] if a.get('id') == chart.get('analysis')), None)
        lines = []
        if an:
            p = an.get('parameters') or {}
            lines.append(f"Análise {an['id']}: {an['method']}")
            lines.append(f"Feita em {local_time(an.get('created', ''))} sobre: {an.get('base', '—')}")
            lines.append(f"Palavras marcadas: {len(an.get('selected', {}))}")
            mk = an.get('method_key')
            if mk == 'similitude':
                lines.append(f"Segmentos de ~{p.get('size')} palavras; índice {p.get('index')}; {p.get('graph')}; até {p.get('max_terms')} palavras no grafo")
            elif mk == 'chd':
                st = an['result']['stats']
                lines.append(f"{len(an['result']['classes'])} classes; {st['percentual_classificado']}% dos segmentos classificados; "
                             f"{st['formas_ativas']} formas ativas; segmentos de ~{p.get('size')} palavras")
            elif mk == 'especificidades':
                lines.append(f"Variável: {p.get('variable')}; {len(an['result']['mods'])} modalidades")
            elif mk == 'estatisticas':
                lines.append('Todas as palavras do corpus (sem seleção)')
            elif mk == 'nuvem':
                lines.append(f"Até {p.get('top')} palavras; frequência mínima {p.get('minimum')}")
            else:
                lines.append(f"Mostrando até {p.get('top')} formas; frequência mínima {p.get('minimum')}")
        else:
            rep = chart.get('import_report') or {}
            lines.append(f"Origem: {chart.get('source', 'externa')}")
            if rep.get('recuperacao'):
                lines.append(f"Importação: {rep['recuperacao']}")
        lines.append('Editado manualmente' + (f" (aviso aceito em {local_time(chart['notice_accepted'])})" if chart.get('notice_accepted') else '')
                     if chart.get('manual_edit') else 'Versão original (sem edição manual)')
        lines.append('Os números ficam em Resultados; editar o gráfico não os altera.')
        return '\n'.join(lines)

    def clear(self):
        self.chart = None; self.enabled = False; self.undo = []; self.redo = []; self.draw([]); self.info.clear(); self.loaded.emit()

    # ------------------------------------------------------------ desenho
    def make_item(self, e):
        return make_graphics_item(self.scene, e, self.window.project.data.setdefault('assets', {}), self.enabled)

    def draw(self, elements):
        self.syncing = True; self.scene.clear(); self.items = []; self.layers.clear()
        self.elements = copy.deepcopy(elements)
        for i, e in enumerate(self.elements):
            item = self.make_item(e); item.setZValue(i); self.items.append(item)
            li = QTreeWidgetItem([e['name'], '', '']); li.setFlags(li.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
            li.setCheckState(1, Qt.Checked if e.get('visible', True) else Qt.Unchecked)
            li.setCheckState(2, Qt.Checked if e.get('locked') else Qt.Unchecked)
            li.setToolTip(0, f"{e['type']} • papel: {e.get('role') or '—'}" + (f" • grupo {e['group']}" if e.get('group') else '') +
                          (f" • dado: {e['data_ref']}" if e.get('data_ref') else ''))
            self.layers.addTopLevelItem(li)
        self.syncing = False; self.filter_layers(self.find.text()); self.update_controls(); self.load_props()
        rect = self.scene.itemsBoundingRect().united(QRectF(0, 0, 1000, 700)); self.scene.setSceneRect(rect.adjusted(-400, -400, 400, 400))
        if self.view.auto_fit:  # depois de uma edição, o zoom e a posição escolhidos pelo usuário ficam como estavam
            self.view.fit()
        self.view.viewport().update()

    def analysis_of(self, chart):
        if not chart or not chart.get('analysis'):
            return None
        return next((a for a in self.window.project.data['analyses'] if a.get('id') == chart['analysis']), None)

    def choose_style(self):
        if self.host is not None:  # painel Estilo da janela do editor
            self.host.open(panel='style'); return
        self.style_window()

    def style_window(self):
        """Janela grande "Estilo e modelo", com prévia ao lado dos ajustes."""
        an = self.analysis_of(self.chart)
        if not an:
            QMessageBox.information(self, 'Estilo e modelo', 'Os modelos de estilo valem para gráficos gerados por uma análise do GraphoriText. '
                                    'Gráficos importados de outros programas podem ser ajustados em Habilitar edição.'); return
        from style_dialog import StyleDialog
        kind = self.chart.get('kind') or an.get('method_key', 'frequências')
        dlg = StyleDialog(self, kind, an, self.chart.get('style'))
        if dlg.exec() != QDialog.Accepted:
            return
        self.apply_style(dlg.chosen_style())

    def apply_style(self, style, ask=True):
        """Redesenha o gráfico com o estilo; edições manuais anteriores podem virar uma cópia."""
        import chart_styles as S
        chart = self.chart; an = self.analysis_of(chart); kind = chart.get('kind') or an.get('method_key', 'frequências')
        els = S.build(kind, an, style['params'])
        target = chart
        if chart.get('manual_edit') and ask:
            box = QMessageBox(self); box.setWindowTitle('Estilo e modelo'); box.setIcon(QMessageBox.Question)
            box.setText('Este gráfico tem edições manuais (posições, cores ou textos ajustados à mão). O novo estilo redesenha o gráfico '
                        'a partir dos dados, e essas edições não seriam mantidas.')
            copy_btn = box.addButton('Criar uma cópia com o novo estilo', QMessageBox.AcceptRole)
            box.addButton('Substituir as edições', QMessageBox.DestructiveRole); cancel = box.addButton('Cancelar', QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is cancel:
                return
            if box.clickedButton() is copy_btn:
                target = copy.deepcopy(chart); n = sum(1 for c in self.charts() if c.get('analysis') == chart.get('analysis'))
                target['name'] = f"{chart['name'].split(' • estilo')[0]} • estilo {n + 1}"; target['created'] = now()
                self.charts().append(target)
        target.update(original=G.clone(els), edited=G.clone(els), manual_edit=False, style=copy.deepcopy(style))
        target.pop('notice_accepted', None)
        self.window.project.log('Aplicar estilo de gráfico', f"{target['name']}: modelo {style['template']}")
        self.window.changed(text=False); self.load(target)

    def update_controls(self):
        for w in self.tools + [self.apply_btn, self.p_color, self.p_fill, self.p_halo_color]:
            w.setEnabled(self.enabled)
        self.load_quick()
        if not self.chart:
            self.state.setText('Sem gráfico')
        else:
            self.state.setText('Versão editada' if self.chart.get('manual_edit') else 'Original')
            self.banner.setText('Edição manual habilitada • clique ou arraste uma área para selecionar; alças quadradas aumentam ou diminuem; '
                                'o botão Girar liga as alças de girar; duplo clique num texto reescreve; < e > redimensionam, [ e ] giram; Ctrl+roda para zoom; '
                                'setas movem a seleção. A edição altera apenas a apresentação.' if self.enabled else
                                'Modelos, cores e tamanhos: painel Estilo (os números da análise não mudam). Para mover, apagar ou acrescentar '
                                'elementos à mão, use Habilitar edição.')
        if self.host is not None:
            self.host.sync_controls()

    def snapshot(self):
        out = []
        for e, item in zip(self.elements, self.items):
            e = dict(e); e.update(x=round(item.pos().x(), 2), y=round(item.pos().y(), 2), scale=item.scale(), angle=item.rotation()); out.append(e)
        return out

    # ------------------------------------------------------ autorização
    def enable(self):
        """Pede o aceite do aviso de responsabilidade e libera a edição manual. Devolve True se a edição ficou liberada."""
        if not self.chart:
            return False
        if self.enabled:
            return True
        if QMessageBox.question(self, 'Responsabilidade pela edição', NOTICE, QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return False
        self.enabled = True; self.chart['notice_accepted'] = now()
        self.chart.setdefault('edit_sessions', []).append(dict(accepted=now()))
        self.window.project.log('Aviso de edição aceito', self.chart['name']); self.draw(self.snapshot()); self.window.changed(text=False)
        return True

    # ---------------------------------------------------------- seleção
    def selected_indexes(self):
        try:
            return [i for i, it in enumerate(self.items) if it.isSelected()]
        except RuntimeError:  # itens já destruídos (cena sendo limpa ou programa fechando)
            return []

    def list_selected(self):
        if self.syncing:
            return
        self.syncing = True
        rows = {self.layers.indexOfTopLevelItem(li) for li in self.layers.selectedItems()}
        for i, item in enumerate(self.items):
            item.setSelected(i in rows and bool(item.flags() & QGraphicsItem.ItemIsSelectable))
        if rows:
            r = min(rows); self.view.centerOn(self.items[r])  # localizar no canvas
        self.syncing = False; self.load_props()

    def scene_selected(self):
        if self.syncing:
            return
        self.syncing = True
        sel = self.selected_indexes(); groups = {self.elements[i]['group'] for i in sel if self.elements[i].get('group')}
        if groups:
            for i, e in enumerate(self.elements):
                if e.get('group') in groups and not e.get('locked'):
                    self.items[i].setSelected(True)
            sel = self.selected_indexes()
        want = set(sel); self.layers.blockSignals(True)
        for i in range(self.layers.topLevelItemCount()):
            li = self.layers.topLevelItem(i)
            if li.isSelected() != (i in want):
                li.setSelected(i in want)
        self.layers.blockSignals(False)
        if sel:
            self.layers.scrollToItem(self.layers.topLevelItem(sel[0]))
        self.syncing = False; self.load_props(); self.selection.emit(len(sel))
        self.view.viewport().update(); self.mode_changed()

    def filter_layers(self, text):
        t = (text or '').casefold()
        for i in range(self.layers.topLevelItemCount()):
            li = self.layers.topLevelItem(i); li.setHidden(bool(t) and t not in li.text(0).casefold())

    def load_props(self):
        sel = self.selected_indexes()
        self.props_scroll.setVisible(bool(sel)); self.no_sel.setVisible(not sel)
        types = {self.elements[i]['type'] for i in sel}
        is_text = types == {'text'}
        for key in ('x', 'y'):
            self.rows_widgets[key].setVisible(len(sel) == 1)
            lab = self.props.layout().labelForField(self.rows_widgets[key])
            if lab: lab.setVisible(len(sel) == 1)
        for key in ('text', 'family', 'font', 'bold', 'italic', 'halo', 'halo_color'):
            self.rows_widgets[key].setVisible(bool(sel) and is_text); self.props.layout().labelForField(self.rows_widgets[key]) and \
                self.props.layout().labelForField(self.rows_widgets[key]).setVisible(bool(sel) and is_text)
        stroke_types = {'line', 'rect', 'ellipse', 'path'}
        has_stroke = bool(sel) and bool(types) and types <= stroke_types
        self.rows_widgets['width'].setVisible(has_stroke)
        lab = self.props.layout().labelForField(self.p_width)
        if lab: lab.setVisible(has_stroke)
        self.p_fill.setVisible(bool(sel) and bool(types & {'rect', 'ellipse', 'path'}))
        self.p_text.setEnabled(len(sel) == 1)
        if not sel:
            return
        e = self.elements[sel[0]]
        self.p_x.setValue(float(e.get('x', 0))); self.p_y.setValue(float(e.get('y', 0))); self.p_halo.setValue(float(e.get('halo') or 0))
        self.p_text.setText(e.get('text', '')); self.p_font.setCurrentFont(QFont(e.get('family') or FONT_FALLBACK))
        self.p_size.setValue(float(e.get('font', 14))); self.p_bold.setChecked(bool(e.get('bold'))); self.p_italic.setChecked(bool(e.get('italic')))
        self.p_width.setValue(float(e.get('width', 1))); self.p_opacity.setValue(int(round(100 * float(e.get('opacity', 1)))))
        self.p_scale.setValue(self.items[sel[0]].scale()); self.p_angle.setValue(self.items[sel[0]].rotation())
        self.load_quick()

    def load_quick(self):
        """Atualiza a barra da seleção (fonte, tamanho, cores, rotação) com a primeira camada selecionada."""
        sel = self.selected_indexes() if self.enabled else []
        self.quick.setEnabled(bool(sel)); texts = [i for i in sel if self.elements[i]['type'] == 'text']
        for w in self.q_text_w:
            w.setVisible(bool(texts) or not sel)
        self.q_fill.setVisible(not sel or any(self.elements[i]['type'] in ('rect', 'ellipse', 'path') for i in sel))
        self.q_loading = True
        try:
            if texts:
                e = self.elements[texts[0]]
                self.q_font.setCurrentFont(QFont(e.get('family') or FONT_FALLBACK)); self.q_size.setValue(float(e.get('font', 14)))
                self.q_bold.setChecked(bool(e.get('bold'))); self.q_italic.setChecked(bool(e.get('italic')))
            if sel:
                e = self.elements[sel[0]]; self.q_angle.setValue(self.items[sel[0]].rotation())
                for b, key in ((self.q_color, 'color'), (self.q_fill, 'fill')):
                    c = e.get(key) or ''
                    b.setStyleSheet(f'QPushButton {{ border-left: 14px solid {c}; padding-left: 6px; }}' if c else '')
        finally:
            self.q_loading = False
        self.mode_changed()

    def mode_changed(self):
        if not self.enabled:
            self.q_hint.setText('Habilite a edição manual para mudar fonte, tamanho, cores e girar.')
        elif not self.selected_indexes():
            self.q_hint.setText('Selecione algo no desenho.')
        elif self.view.handle_mode == 'rotate':
            self.q_hint.setText('Girar: arraste uma alça redonda (Ctrl = de 15 em 15°). Desligue “Girar” para redimensionar.')
        else:
            self.q_hint.setText('Arraste uma alça quadrada para aumentar ou diminuir; “Girar” liga as alças de girar; duplo clique num texto reescreve.')

    def quick_set(self, fn, action, text_only=False):
        if self.q_loading:
            return
        self.mutate(lambda e, i: fn(e) if (e['type'] == 'text' or not text_only) else None, action)

    def font_step(self, f):
        self.quick_set(lambda e: e.update(font=round(max(1.0, float(e.get('font', 14)) * f), 1)), 'Alterar tamanho da fonte', text_only=True)

    def quick_angle(self):
        sel = self.selected_indexes()
        if self.q_loading or not self.enabled or not sel:
            return
        d = self.q_angle.value() - self.items[sel[0]].rotation()
        if abs(d) > 1e-6:
            self.rotate_by(d)

    # ------------------------------------------- redimensionar e girar (alças)
    def edit_text(self, i):
        e = self.elements[i]
        text, ok = QInputDialog.getText(self, 'Editar texto', 'Texto:', text=e.get('text', ''))
        if ok and text.strip() and text != e.get('text'):
            before = self.snapshot(); after = copy.deepcopy(before); after[i]['text'] = text
            self.commit(before, after, 'Editar texto'); self.select_indexes([i])

    def selection_rect(self):
        sel = self.selected_indexes()
        if not sel:
            return None
        r = QRectF()
        for i in sel:
            r = r.united(self.items[i].sceneBoundingRect())
        return r

    def begin_transform(self):
        return [(self.items[i], QPointF(self.items[i].pos()), self.items[i].scale(), self.items[i].rotation(), QTransform(self.items[i].transform()))
                for i in self.selected_indexes()]

    @staticmethod
    def apply_transform(states, mode, value, anchor):
        """Redimensiona (value = fator) ou gira (value = graus) os itens em volta do ponto ``anchor``.
        O deslocamento de ancoragem dos textos (transform) acompanha a escala e a rotação."""
        ax, ay = anchor.x(), anchor.y()
        if mode == 'rotate':
            a = math.radians(value); ca, sa = math.cos(a), math.sin(a)
            rot = lambda x, y: (x * ca - y * sa, x * sa + y * ca)
        for item, pos, sc, ang, tr in states:
            if mode == 'rotate':
                dx, dy = rot(pos.x() - ax, pos.y() - ay); item.setPos(ax + dx, ay + dy); item.setRotation(ang + value)
                tx, ty = rot(tr.dx(), tr.dy())
            else:
                item.setPos(ax + (pos.x() - ax) * value, ay + (pos.y() - ay) * value); item.setScale(sc * value)
                tx, ty = tr.dx() * value, tr.dy() * value
            if tr.dx() or tr.dy():
                item.setTransform(QTransform.fromTranslate(tx, ty))

    def finish_transform(self, before, action):
        """Grava o resultado. Nos textos, a escala vira tamanho de fonte (o campo Tamanho mostra o valor novo)."""
        after = self.snapshot()
        if before == after:
            return
        for e in after:
            if e['type'] == 'text' and abs(float(e.get('scale', 1)) - 1) > 1e-6:
                e['font'] = round(float(e.get('font', 14)) * float(e['scale']), 1); e['scale'] = 1
            e['angle'] = round(float(e.get('angle', 0)), 2); e['scale'] = round(float(e.get('scale', 1)), 4)
        sel = self.selected_indexes(); self.keep_mode = True
        try:
            self.commit(before, after, action); self.select_indexes(sel)
        finally:
            self.keep_mode = False
        self.view.viewport().update(); self.mode_changed()

    def scale_by(self, f):
        r = self.selection_rect()
        if not self.enabled or r is None:
            return
        before = self.snapshot(); self.apply_transform(self.begin_transform(), 'scale', f, r.center())
        self.finish_transform(before, 'Redimensionar elementos')

    def rotate_by(self, deg):
        r = self.selection_rect()
        if not self.enabled or r is None:
            return
        before = self.snapshot(); self.apply_transform(self.begin_transform(), 'rotate', deg, r.center())
        self.finish_transform(before, 'Girar elementos')

    def layer_changed(self, li, column):
        if self.syncing or not self.chart:
            return
        i = self.layers.indexOfTopLevelItem(li)
        if not self.enabled:
            self.syncing = True; self.draw(self.elements); self.syncing = False; return
        before = self.snapshot(); e = before[i]; after = copy.deepcopy(before)
        if column == 0 and li.text(0).strip() and li.text(0) != e['name']:
            after[i]['name'] = li.text(0).strip(); action = 'Renomear camada'
        elif column == 1:
            after[i]['visible'] = li.checkState(1) == Qt.Checked; action = 'Mostrar/ocultar camada'
        elif column == 2:
            after[i]['locked'] = li.checkState(2) == Qt.Checked; action = 'Bloquear/desbloquear camada'
        else:
            return
        self.commit(before, after, action)

    def layer_double(self, li, column):
        if column == 0 and self.enabled:
            self.layers.editItem(li, 0)

    # ------------------------------------------------------- histórico
    def commit(self, before, after, action):
        if before == after:
            return
        self.draw(after); self.undo.append(before); self.redo.clear()
        self.persist(action, record=False)

    def record(self, before, action):
        after = self.snapshot()
        if before == after:
            return
        self.undo.append(before); self.redo.clear(); self.elements = after; self.persist(action, record=False)

    def persist(self, action, record=True):
        self.chart['edited'] = self.snapshot(); self.chart['manual_edit'] = self.chart['edited'] != self.chart['original']
        self.chart['edited_at'] = now()
        self.window.project.log(action, self.chart['name']); self.window.changed(text=False); self.update_controls(); self.edited.emit()

    def undo_edit(self):
        if not self.enabled or not self.undo:
            return
        self.redo.append(self.snapshot()); self.draw(self.undo.pop()); self.persist('Desfazer edição')

    def redo_edit(self):
        if not self.enabled or not self.redo:
            return
        self.undo.append(self.snapshot()); self.draw(self.redo.pop()); self.persist('Refazer edição')

    def restore(self):
        if not self.enabled:
            return
        self.commit(self.snapshot(), copy.deepcopy(self.chart['original']), 'Restaurar gráfico original')

    def keyPressEvent(self, event):
        from PySide6.QtGui import QKeySequence
        if event.matches(QKeySequence.Undo):
            self.undo_edit(); return
        if event.matches(QKeySequence.Redo):
            self.redo_edit(); return
        super().keyPressEvent(event)

    # ----------------------------------------------------------- edição
    def mutate(self, fn, action):
        sel = self.selected_indexes()
        if not self.enabled or not sel:
            return False
        before = self.snapshot(); after = copy.deepcopy(before)
        for i in sel:
            fn(after[i], i)
        self.commit(before, after, action); self.select_indexes(sel)
        return True

    def select_indexes(self, idx):
        """Seleciona várias camadas de uma vez, sincronizando a lista de camadas e os painéis uma única vez."""
        self.syncing = True
        try:
            for i in idx:
                if i < len(self.items):
                    self.items[i].setSelected(True)
        finally:
            self.syncing = False
        self.scene_selected()

    def color(self, which='color'):
        if not self.enabled or not self.selected_indexes():
            return
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self.mutate(lambda e, i: e.__setitem__(which, color.name()), 'Alterar cor das camadas')

    def properties(self):
        sel = self.selected_indexes()
        if not self.enabled or not sel:
            return
        single = len(sel) == 1

        def fn(e, i):
            if single:
                e.update(x=round(self.p_x.value(), 2), y=round(self.p_y.value(), 2))
            if e['type'] == 'text':
                e.update(font=self.p_size.value(), family=self.p_font.currentFont().family(), bold=self.p_bold.isChecked(), italic=self.p_italic.isChecked(),
                         halo=self.p_halo.value())
                if e['halo'] and not e.get('halo_color'):
                    e['halo_color'] = '#FFFFFF'
                if single and self.p_text.text():
                    e['text'] = self.p_text.text()
            else:
                e['width'] = self.p_width.value()
            e.update(opacity=self.p_opacity.value() / 100, scale=self.p_scale.value(), angle=self.p_angle.value())
        self.mutate(fn, 'Editar propriedades das camadas')

    def apply_palette(self, name):
        if name not in G.PALETTES:
            return
        colors = G.PALETTES[name]
        counter = {'n': 0}

        def fn(e, i):
            c = colors[counter['n'] % len(colors)]; counter['n'] += 1
            if e['type'] in ('rect', 'ellipse', 'path'):
                e['fill'] = c
            e['color'] = c if e['type'] != 'path' or e.get('color') else e.get('color')
        if not self.mutate(fn, f'Aplicar paleta {name}'):
            QMessageBox.information(self, 'Paleta', 'Habilite a edição e selecione as camadas que receberão as cores (ordem das camadas).')

    @staticmethod
    def new_id():
        import uuid
        return 'n' + uuid.uuid4().hex[:11]

    def add_elements(self, new, action):
        """Acrescenta camadas novas (anotações) por cima do gráfico e as deixa selecionadas."""
        if not self.enabled or not new:
            return
        before = self.snapshot(); ids = {e['id'] for e in new}
        self.commit(before, before + new, action)
        for i, e in enumerate(self.elements):
            self.items[i].setSelected(e['id'] in ids)

    def add_text(self, p):
        text, ok = QInputDialog.getText(self, 'Texto novo', 'Texto:')
        if ok and text.strip():
            fam = ((self.chart or {}).get('style') or {}).get('params', {}).get('font_family') or FONT_FALLBACK
            self.add_elements([G.element('text', 'Texto: ' + text.strip()[:40], id=self.new_id(), text=text.strip(), x=round(p.x(), 2),
                                         y=round(p.y(), 2), font=18, family=fam, color='#1F2D3A', anchor='middle', vcenter=True,
                                         role='annotation')], 'Acrescentar texto')

    def add_shape(self, tool, p0, p1):
        x0, y0, x1, y1 = p0.x(), p0.y(), p1.x(), p1.y()
        if abs(x1 - x0) < 4 and abs(y1 - y0) < 4:  # clique sem arrastar: tamanho padrão
            x1, y1 = x0 + 140, y0 + (0 if tool == 'line' else 80)
        if tool == 'line':
            e = G.element('line', 'Linha', id=self.new_id(), geometry=[round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)], x=0, y=0,
                          color='#1F2D3A', width=2, role='annotation')
        else:
            l, t, w, h = min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)
            if tool == 'rect':
                e = G.element('rect', 'Retângulo', id=self.new_id(), geometry=[0, 0, round(w, 2), round(h, 2)], x=round(l, 2), y=round(t, 2),
                              color='#4889DF', fill='#DCE8FA', width=2, opacity=0.45, role='annotation')
            else:
                e = G.element('ellipse', 'Elipse', id=self.new_id(), geometry=[round(-w / 2, 2), round(-h / 2, 2), round(w, 2), round(h, 2)],
                              x=round(l + w / 2, 2), y=round(t + h / 2, 2), color='#4889DF', fill='#DCE8FA', width=2, opacity=0.45, role='annotation')
        self.add_elements([e], {'line': 'Desenhar linha', 'rect': 'Desenhar retângulo'}.get(tool, 'Desenhar elipse'))

    def delete_selected(self):
        sel = [i for i in self.selected_indexes() if not self.elements[i].get('locked')]
        if not self.enabled or not sel:
            return
        before = self.snapshot(); after = [e for i, e in enumerate(before) if i not in sel]
        self.commit(before, after, 'Excluir camadas')

    def duplicate(self):
        sel = self.selected_indexes()
        if not self.enabled or not sel:
            return
        new = []
        for i in sel:
            e = copy.deepcopy(self.snapshot()[i]); e.update(id=self.new_id(), x=round(e['x'] + 12, 2), y=round(e['y'] + 12, 2),
                                                          name=e['name'] + ' (cópia)', locked=False, group='')
            new.append(e)
        self.add_elements(new, 'Duplicar camadas')

    def nudge(self, dx, dy):
        if self.enabled:
            self.mutate(lambda e, i: e.update(x=round(e['x'] + dx, 2), y=round(e['y'] + dy, 2)), 'Mover com o teclado')

    def select_all(self):
        self.select_indexes([i for i, item in enumerate(self.items) if item.flags() & QGraphicsItem.ItemIsSelectable and item.isVisible()])

    def group(self):
        sel = self.selected_indexes()
        if len(sel) < 2:
            return
        gid = 'g' + now().replace(':', '').replace('-', '')[-10:] + str(len(sel))
        self.mutate(lambda e, i: e.__setitem__('group', gid), 'Agrupar camadas')

    def ungroup(self):
        self.mutate(lambda e, i: e.__setitem__('group', ''), 'Desagrupar camadas')

    def zorder(self, how):
        sel = self.selected_indexes()
        if not self.enabled or not sel:
            return
        before = self.snapshot(); els = copy.deepcopy(before); chosen = [els[i] for i in sel]; rest = [e for i, e in enumerate(els) if i not in sel]
        if how == 'front':
            after = rest + chosen
        elif how == 'back':
            after = chosen + rest
        else:
            after = list(els); order = sel if how == 'down' else list(reversed(sel))
            for i in order:
                j = i - 1 if how == 'down' else i + 1
                if 0 <= j < len(after) and j not in sel:
                    after[i], after[j] = after[j], after[i]
        ids = {e['id'] for e in chosen}
        self.commit(before, after, 'Alterar ordem das camadas')
        self.select_indexes([i for i, e in enumerate(self.elements) if e['id'] in ids])

    def do_align(self, idx):
        sel = self.selected_indexes()
        if not self.enabled or len(sel) < 2:
            return
        rects = {i: self.items[i].sceneBoundingRect() for i in sel}
        L = min(r.left() for r in rects.values()); R = max(r.right() for r in rects.values())
        T = min(r.top() for r in rects.values()); B = max(r.bottom() for r in rects.values())
        cx = (L + R) / 2; cy = (T + B) / 2
        moves = {}
        if idx in (1, 2, 3, 4, 5, 6):
            for i, r in rects.items():
                dx = {1: L - r.left(), 2: cx - r.center().x(), 3: R - r.right()}.get(idx, 0)
                dy = {4: T - r.top(), 5: cy - r.center().y(), 6: B - r.bottom()}.get(idx, 0)
                moves[i] = (dx, dy)
        elif idx in (7, 8) and len(sel) >= 3:
            horiz = idx == 7
            order = sorted(sel, key=lambda i: rects[i].left() if horiz else rects[i].top())
            total = sum(rects[i].width() if horiz else rects[i].height() for i in order)
            gap = ((R - L if horiz else B - T) - total) / (len(order) - 1)
            pos = L if horiz else T
            for i in order:
                r = rects[i]
                moves[i] = ((pos - r.left(), 0) if horiz else (0, pos - r.top()))
                pos += (r.width() if horiz else r.height()) + gap
        else:
            return
        names = ['', 'Alinhar à esquerda', 'Centralizar horizontalmente', 'Alinhar à direita', 'Alinhar ao topo', 'Centralizar verticalmente',
                 'Alinhar à base', 'Distribuir horizontalmente', 'Distribuir verticalmente']
        self.mutate(lambda e, i: e.update(x=round(e['x'] + moves.get(i, (0, 0))[0], 2), y=round(e['y'] + moves.get(i, (0, 0))[1], 2)), names[idx])

    # -------------------------------------------------------- exportação
    def bounds(self):
        return chart_bounds(self.snapshot(), self.scene)

    def transparent(self):
        st = (self.chart or {}).get('style')
        return bool(st) and not st.get('params', {}).get('background')

    def metadata(self):
        c = self.chart
        return dict(programa='GraphoriText', grafico=c['name'], analise=c.get('analysis'), origem=c.get('source', 'análise GraphoriText'),
                    versao='editada' if c.get('manual_edit') else 'original', manual_edit=c.get('manual_edit', False),
                    notice_accepted=c.get('notice_accepted'), edited_at=c.get('edited_at'),
                    aviso='Edição manual altera apenas a representação visual; dados analíticos preservados na análise de origem.')

    def svg(self, path=None):
        if not self.chart:
            return
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, 'Exportar gráfico vetorial', self.chart['name'] + '.svg', 'SVG (*.svg)')
        if not path:
            return
        text = G.to_svg(self.snapshot(), self.metadata(), self.bounds(), self.window.project.data.get('assets', {}))
        self.window.safe(lambda: Path(path).write_text('<?xml version="1.0" encoding="utf-8"?>\n' + text, encoding='utf-8'))
        self.window.project.log('Exportar SVG', f"{self.chart['name']} → {Path(path).name}")

    def render_to(self, painter, target):
        sel = self.selected_indexes(); self.syncing = True
        try:  # exporta sem as marcas de seleção; a seleção volta depois, sem mexer nos painéis
            self.scene.clearSelection()
            x, y, w, h = self.bounds(); self.scene.render(painter, target, QRectF(x, y, w, h))
            for i in sel:
                self.items[i].setSelected(True)
        finally:
            self.syncing = False

    def png(self, path=None, width=None):
        if not self.chart:
            return
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, 'Exportar imagem', self.chart['name'] + '.png', 'PNG (*.png)')
        if not path:
            return
        if width is None:
            width, ok = QInputDialog.getInt(self, 'Resolução do PNG', 'Largura em pixels (a altura segue a proporção):', 3000, 300, 20000, 100)
            if not ok:
                return
        x, y, w, h = self.bounds(); height = max(1, int(round(width * h / w)))
        image = QImage(width, height, QImage.Format_ARGB32); image.fill(Qt.transparent if self.transparent() else Qt.white)
        painter = QPainter(image); painter.setRenderHint(QPainter.Antialiasing); painter.setRenderHint(QPainter.TextAntialiasing)
        self.render_to(painter, QRectF(0, 0, width, height)); painter.end()
        image.setText('GraphoriText', json.dumps(self.metadata(), ensure_ascii=False))
        if not image.save(path):
            QMessageBox.warning(self, 'Exportação', 'Não foi possível salvar a imagem.')
        else:
            self.window.project.log('Exportar PNG', f"{self.chart['name']} → {Path(path).name} ({width}×{height})")

    def pdf(self, path=None):
        if not self.chart:
            return
        from PySide6.QtGui import QPdfWriter
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, 'Exportar PDF vetorial', self.chart['name'] + '.pdf', 'PDF (*.pdf)')
        if not path:
            return
        x, y, w, h = self.bounds()
        writer = QPdfWriter(path); writer.setResolution(300)
        writer.setPageSize(QPageSize(QSizeF(w / 96 * 25.4, h / 96 * 25.4), QPageSize.Millimeter)); writer.setPageMargins(QMarginsF(0, 0, 0, 0))
        writer.setTitle(self.chart['name']); writer.setCreator('GraphoriText')
        painter = QPainter(writer); self.render_to(painter, QRectF(0, 0, writer.width(), writer.height())); painter.end()
        self.window.project.log('Exportar PDF', f"{self.chart['name']} → {Path(path).name}")

    # ------------------------------------------------------ resultado externo
    def import_external(self, path=None, options=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, 'Importar resultado externo', '', 'Gráficos (*.svg *.png *.jpg *.jpeg)')
        if not path:
            return
        path = Path(path); raw = path.read_bytes(); w = self.window
        if path.suffix.lower() == '.svg':
            try:
                els, rep = G.from_svg(raw.decode('utf-8', errors='replace'))
            except Exception as e:
                QMessageBox.warning(self, 'SVG', f'Não foi possível ler o SVG: {e}'); return
            msg = (f"Objetos vetoriais recuperados: {rep['recovered'] or 'nenhum'}.\nNão suportados (ignorados): {rep['unsupported'] or 'nenhum'}."
                   + ("\nO exportador converteu textos em contornos (glifos): eles chegam como formas, não como texto editável." if rep['glyph_text'] else ''))
            self.add_external(path.name, els, dict(tipo='svg', recuperacao='objetos vetoriais reais', **rep), msg)
            return
        options = options or self.ask_raster_options()
        if options is None:
            return
        aid, data = G.image_asset(raw, 'image/png' if path.suffix.lower() == '.png' else 'image/jpeg')
        w.project.data.setdefault('assets', {})[aid] = data

        def work(progress):
            from PySide6.QtGui import QImage as QI
            img = QI(); img.loadFromData(raw); size = (img.width(), img.height())
            words = G.ocr_words(raw) if options['ocr'] else []
            progress(50)
            conns = G.reconstruct_connections(raw, words)[0] if options['connections'] else []
            bars, chd = (G.reconstruct_chd(raw, words)[:2]) if options['chd'] else ([], [])
            return G.raster_layers(raw, aid, size, words, conns, bars, chd), dict(palavras_ocr=len(words), conexoes=len(conns), barras=len(bars), ligacoes=len(chd))

        def done(res):
            els, rep = res
            self.add_external(path.name, els, dict(tipo='imagem', recuperacao='imagem-base + reconstrução aproximada (não são os dados originais)', **rep),
                              f"Imagem importada como camada-base bloqueada. Reconstruções: {rep}. "
                              "Camadas reconstruídas são aproximações visuais para edição; não recuperam dados nem o texto original.")
        w.run_job(work, done, 'Importando e reconstruindo camadas da imagem')

    def ask_raster_options(self):
        from ingest import ocr_available
        d = QDialog(self); d.setWindowTitle('Importar imagem'); l = QVBoxLayout(d)
        info = QLabel('A imagem será a camada-base (bloqueada). Opcionalmente, o GraphoriText pode reconstruir camadas editáveis por cima. '
                      'Isso é uma aproximação: não recupera dados nem texto originais do PNG.'); info.setWordWrap(True); l.addWidget(info)
        avail = ocr_available()
        ocr = QCheckBox('Reconhecer palavras (OCR local)' + ('' if avail else ' — indisponível: instale rapidocr e opencv')); ocr.setChecked(avail); ocr.setEnabled(avail)
        con = QCheckBox('Reconstruir conexões (similitude)'); con.setEnabled(avail)
        chd = QCheckBox('Reconstruir barras e ligações (dendrograma CHD)'); chd.setEnabled(avail)
        for c in (ocr, con, chd):
            l.addWidget(c)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); l.addWidget(bb)
        if d.exec() != QDialog.Accepted:
            return None
        return dict(ocr=ocr.isChecked(), connections=con.isChecked(), chd=chd.isChecked())

    def add_external(self, name, els, report, message):
        p = self.window.project
        chart = dict(name=f'Externo: {name}', analysis=None, source=f'arquivo externo: {name}', import_report=report,
                     original=G.clone(els), edited=G.clone(els), manual_edit=False, created=now())
        p.data['charts'].append(chart)
        p.log('Importar resultado externo', f'{name}; {report.get("recuperacao")}')
        self.window.changed(text=False); self.load(chart)
        QMessageBox.information(self, 'Resultado externo', message)
