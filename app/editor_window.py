"""Janela própria do editor de gráficos, organizada como os programas de desenho (Inkscape, BioRender).

* menus no alto (Arquivo, Editar, Objeto, Exibir);
* barra de comandos (habilitar edição, desfazer, agrupar, ordem, alinhamento, paleta, zoom);
* caixa de ferramentas vertical à esquerda (selecionar, mover a vista, zoom, texto, retângulo, elipse, linha);
* área de desenho no centro, com a página branca sobre fundo cinza;
* painéis encaixáveis à direita (Estilo, Propriedades, Camadas, Sobre o gráfico), que podem ser
  arrastados, agrupados em abas ou soltos como janelas;
* barra de estado embaixo (dica da ferramenta, seleção, posição do cursor e zoom).

A disposição dos painéis e o tamanho da janela ficam guardados para a próxima vez.
"""
import math

from PySide6.QtCore import Qt, QPointF, QRectF, QSettings, QSize
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QFont
from PySide6.QtWidgets import (QComboBox, QDockWidget, QLabel, QMainWindow, QTabWidget, QToolBar, QToolButton, QWidget,
                               QSizePolicy)

import graphics as G

INK = '#2B2F38'
TINT = '#DCE8FA'  # azul-claro da marca GraphoriText


def icon(name, size=24):
    """Ícones desenhados no próprio programa (traço simples, legível em qualquer tela)."""
    pm = QPixmap(size * 2, size * 2); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.scale(2, 2)
    pen = QPen(QColor(INK), 1.8); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin); p.setPen(pen)
    s = size
    if name == 'select':
        poly = QPolygonF([QPointF(6, 3), QPointF(6, 19), QPointF(10.5, 14.8), QPointF(13.5, 21), QPointF(16, 19.8), QPointF(13, 13.8),
                          QPointF(19, 13.5)])
        p.setBrush(QColor(INK)); p.drawPolygon(poly)
    elif name == 'hand':
        for x0, y0, x1, y1 in ((12, 3, 12, 21), (3, 12, 21, 12)):
            p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
        for a in (0, 90, 180, 270):
            r = math.radians(a); cx, cy = 12 + 9 * math.cos(r), 12 + 9 * math.sin(r)
            for d in (-1, 1):
                rr = r + math.pi + d * 0.6; p.drawLine(QPointF(cx, cy), QPointF(cx + 4 * math.cos(rr), cy + 4 * math.sin(rr)))
    elif name in ('zoom', 'zoom_in', 'zoom_out'):
        p.drawEllipse(QRectF(3.5, 3.5, 12, 12)); p.drawLine(QPointF(14, 14), QPointF(20.5, 20.5))
        if name != 'zoom':
            p.drawLine(QPointF(6.5, 9.5), QPointF(12.5, 9.5))
        if name == 'zoom_in':
            p.drawLine(QPointF(9.5, 6.5), QPointF(9.5, 12.5))
    elif name == 'fit':
        for x, y, dx, dy in ((3, 3, 1, 1), (21, 3, -1, 1), (3, 21, 1, -1), (21, 21, -1, -1)):
            p.drawLine(QPointF(x, y), QPointF(x + 6 * dx, y)); p.drawLine(QPointF(x, y), QPointF(x, y + 6 * dy))
        p.drawRect(QRectF(8, 8, 8, 8))
    elif name == 'text':
        f = QFont('Georgia'); f.setPixelSize(19); f.setBold(True); p.setFont(f); p.drawText(QRectF(0, 0, s, s), Qt.AlignCenter, 'T')
    elif name == 'rect':
        p.setBrush(QColor(TINT)); p.drawRoundedRect(QRectF(3.5, 6, 17, 12), 1.5, 1.5)
    elif name == 'ellipse':
        p.setBrush(QColor(TINT)); p.drawEllipse(QRectF(3.5, 5.5, 17, 13))
    elif name == 'line':
        p.drawLine(QPointF(4, 20), QPointF(20, 4)); p.setBrush(QColor(INK))
        p.drawEllipse(QRectF(2.5, 18.5, 3, 3)); p.drawEllipse(QRectF(18.5, 2.5, 3, 3))
    elif name in ('undo', 'redo'):
        path = QPainterPath(); m = 1 if name == 'undo' else -1
        if m == 1:
            path.moveTo(7, 9); path.cubicTo(13, 4, 21, 8, 19, 16); path.lineTo(17, 19)
            p.drawPath(path); p.drawLine(QPointF(7, 9), QPointF(7, 3.5)); p.drawLine(QPointF(7, 9), QPointF(12.5, 9.5))
        else:
            path.moveTo(17, 9); path.cubicTo(11, 4, 3, 8, 5, 16); path.lineTo(7, 19)
            p.drawPath(path); p.drawLine(QPointF(17, 9), QPointF(17, 3.5)); p.drawLine(QPointF(17, 9), QPointF(11.5, 9.5))
    elif name == 'restore':
        p.drawArc(QRectF(4, 4, 16, 16), 60 * 16, 300 * 16); p.drawLine(QPointF(16, 3), QPointF(17.2, 6.8)); p.drawLine(QPointF(17.2, 6.8), QPointF(13.3, 7.6))
        p.drawLine(QPointF(12, 8), QPointF(12, 12)); p.drawLine(QPointF(12, 12), QPointF(15, 14))
    elif name in ('group', 'ungroup'):
        p.setBrush(QColor(TINT)); p.drawRect(QRectF(4, 4, 9, 9)); p.drawEllipse(QRectF(11, 11, 9, 9))
        pen2 = QPen(QColor(INK), 1.2); pen2.setDashPattern([2, 2]); p.setPen(pen2); p.setBrush(Qt.NoBrush)
        if name == 'group':
            p.drawRect(QRectF(2, 2, 20, 20))
    elif name in ('front', 'back', 'raise', 'lower'):
        top = name in ('front', 'raise')
        p.setBrush(QColor('#C9D3DB') if top else QColor('#4889DF')); p.drawRect(QRectF(3, 3, 11, 11))
        p.setBrush(QColor('#4889DF') if top else QColor('#C9D3DB')); p.drawRect(QRectF(10, 10, 11, 11))
        if name in ('raise', 'lower'):
            y0, y1 = (21, 15) if name == 'raise' else (15, 21)
            p.drawLine(QPointF(5, y0), QPointF(5, y1))
    elif name.startswith('align_') or name.startswith('dist_'):
        p.setBrush(QColor(TINT)); k = name.split('_', 1)[1]
        if k in ('left', 'hcenter', 'right'):
            x = {'left': 4, 'hcenter': 12, 'right': 20}[k]; p.drawLine(QPointF(x, 2), QPointF(x, 22))
            for y, w in ((5, 12), (13, 7)):
                x0 = 4 if k == 'left' else (20 - w if k == 'right' else 12 - w / 2)
                p.drawRect(QRectF(x0, y, w, 5))
        elif k in ('top', 'vcenter', 'bottom'):
            y = {'top': 4, 'vcenter': 12, 'bottom': 20}[k]; p.drawLine(QPointF(2, y), QPointF(22, y))
            for x, h in ((5, 12), (13, 7)):
                y0 = 4 if k == 'top' else (20 - h if k == 'bottom' else 12 - h / 2)
                p.drawRect(QRectF(x, y0, 5, h))
        elif k == 'h':
            for x in (3, 10, 17):
                p.drawRect(QRectF(x, 8, 4, 8))
        else:
            for y in (3, 10, 17):
                p.drawRect(QRectF(8, y, 8, 4))
    elif name == 'duplicate':
        p.drawRect(QRectF(4, 4, 11, 11)); p.setBrush(QColor(TINT)); p.drawRect(QRectF(9, 9, 11, 11))
    elif name == 'delete':
        p.drawLine(QPointF(5, 6), QPointF(19, 6)); p.drawLine(QPointF(10, 6), QPointF(10, 3.5)); p.drawLine(QPointF(10, 3.5), QPointF(14, 3.5))
        p.drawLine(QPointF(14, 3.5), QPointF(14, 6)); p.drawRect(QRectF(7, 6, 10, 15))
    elif name == 'lock':
        p.drawRect(QRectF(5, 11, 14, 10)); p.drawArc(QRectF(8, 4, 8, 12), 0, 180 * 16)
    elif name == 'export':
        p.drawLine(QPointF(12, 3), QPointF(12, 15)); p.drawLine(QPointF(12, 3), QPointF(8, 7)); p.drawLine(QPointF(12, 3), QPointF(16, 7))
        p.drawLine(QPointF(4, 13), QPointF(4, 20)); p.drawLine(QPointF(4, 20), QPointF(20, 20)); p.drawLine(QPointF(20, 20), QPointF(20, 13))
    elif name == 'import':
        p.drawLine(QPointF(12, 3), QPointF(12, 15)); p.drawLine(QPointF(12, 15), QPointF(8, 11)); p.drawLine(QPointF(12, 15), QPointF(16, 11))
        p.drawLine(QPointF(4, 13), QPointF(4, 20)); p.drawLine(QPointF(4, 20), QPointF(20, 20)); p.drawLine(QPointF(20, 20), QPointF(20, 13))
    elif name == 'edit':
        p.drawLine(QPointF(5, 19), QPointF(17, 7)); p.drawLine(QPointF(15, 5), QPointF(19, 9)); p.drawLine(QPointF(5, 19), QPointF(4, 20.5))
    elif name == 'style':
        p.setBrush(QColor('#4889DF')); p.drawEllipse(QRectF(3, 3, 8, 8)); p.setBrush(QColor('#E13C88')); p.drawEllipse(QRectF(13, 3, 8, 8))
        p.setBrush(QColor('#54C054')); p.drawEllipse(QRectF(3, 13, 8, 8)); p.setBrush(QColor('#EEB143')); p.drawEllipse(QRectF(13, 13, 8, 8))
    p.end()
    return QIcon(pm)


TOOLS = [('select', 'Selecionar e mover', 'S', 'Clique para selecionar; arraste uma área para selecionar várias camadas; Shift/Ctrl+clique soma à seleção.'),
         ('hand', 'Mover a vista', 'H', 'Arraste para mover a vista (também funciona com o botão do meio do mouse).'),
         ('zoom', 'Zoom', 'Z', 'Clique para ampliar; clique com o botão direito (ou Shift+clique) para reduzir.'),
         ('text', 'Texto', 'T', 'Clique no desenho para escrever um texto novo.'),
         ('rect', 'Retângulo', 'R', 'Arraste para desenhar um retângulo (um clique cria um de tamanho padrão).'),
         ('ellipse', 'Elipse', 'E', 'Arraste para desenhar uma elipse ou um círculo.'),
         ('line', 'Linha', 'L', 'Arraste para desenhar uma linha (seta, chave, destaque).')]


class EditorWindow(QMainWindow):
    def __init__(self, main, editor):
        super().__init__(main, Qt.Window); self.main = main; self.editor = editor; editor.host = self
        self.setObjectName('EditorGraficos'); self.setWindowTitle('Editor de gráficos — GraphoriText')
        self.setCentralWidget(editor)
        self.setDockOptions(QMainWindow.AnimatedDocks | QMainWindow.AllowTabbedDocks | QMainWindow.AllowNestedDocks)
        self.setTabPosition(Qt.AllDockWidgetAreas, QTabWidget.North); self.setIconSize(QSize(22, 22))
        self.edit_actions = []; self.applying = False; self.panel_chart = None
        self.build_actions(); self.build_menus(); self.build_toolbars(); self.build_docks(); self.build_status()
        editor.loaded.connect(self.chart_loaded); editor.edited.connect(self.sync_controls); editor.selection.connect(self.show_selection)
        editor.view.zoomed.connect(self.show_zoom); editor.view.moved.connect(self.show_pos)
        from ui_common import fit_window
        fit_window(self, 1560, 960)
        st = QSettings()
        geo = st.value('editor/geometria'); state = st.value('editor/paineis')
        if geo is not None:
            self.restoreGeometry(geo)
        self.fresh_layout = state is None
        if state is not None:
            self.restoreState(state)
        self.set_tool('select'); self.sync_controls()

    # ------------------------------------------------------------ ações
    def act(self, text, fn, shortcut=None, icon_name=None, tip=None, edit=False, canvas=False):
        a = QAction(icon(icon_name) if icon_name else QIcon(), text, self)
        if shortcut:
            a.setShortcuts([QKeySequence(k) for k in (shortcut if isinstance(shortcut, (list, tuple)) else [shortcut])])
            if canvas:  # atalhos de uma tecla só valem com o foco no desenho (não atrapalham a digitação nos painéis)
                a.setShortcutContext(Qt.WidgetShortcut); self.editor.view.addAction(a)
        tip_text = (tip or text) + (f" ({a.shortcut().toString(QKeySequence.NativeText)})" if shortcut else '')
        a.setToolTip(tip_text); a.setStatusTip(tip or text); a.triggered.connect(lambda _=False: fn())
        if edit:
            self.edit_actions.append(a)
        return a

    def build_actions(self):
        e = self.editor
        A = self.A = {}
        A['enable'] = self.act('Habilitar edição manual…', e.enable, icon_name='edit',
                               tip='Libera mover, apagar, desenhar e editar camadas (com aviso de responsabilidade)')
        A['undo'] = self.act('Desfazer', e.undo_edit, QKeySequence.Undo, 'undo', edit=True)
        A['redo'] = self.act('Refazer', e.redo_edit, ['Ctrl+Y', 'Ctrl+Shift+Z'], 'redo', edit=True)
        A['restore'] = self.act('Restaurar original', e.restore, None, 'restore', 'Volta ao gráfico gerado pela análise', edit=True)
        A['all'] = self.act('Selecionar tudo', e.select_all, 'Ctrl+A', canvas=True)
        A['dup'] = self.act('Duplicar', e.duplicate, 'Ctrl+D', 'duplicate', edit=True, canvas=True)
        A['del'] = self.act('Excluir seleção', e.delete_selected, [QKeySequence.Delete, 'Backspace'], 'delete',
                            'Tira as camadas selecionadas do gráfico editado (o original continua guardado)', edit=True, canvas=True)
        A['group'] = self.act('Agrupar', e.group, 'Ctrl+G', 'group', edit=True)
        A['ungroup'] = self.act('Desagrupar', e.ungroup, 'Ctrl+Shift+G', 'ungroup', edit=True)
        A['front'] = self.act('Trazer para a frente', lambda: e.zorder('front'), 'Home', 'front', edit=True, canvas=True)
        A['back'] = self.act('Enviar para trás', lambda: e.zorder('back'), 'End', 'back', edit=True, canvas=True)
        A['raise'] = self.act('Subir uma camada', lambda: e.zorder('up'), 'PgUp', 'raise', edit=True, canvas=True)
        A['lower'] = self.act('Descer uma camada', lambda: e.zorder('down'), 'PgDown', 'lower', edit=True, canvas=True)
        names = [('align_left', 'Alinhar à esquerda', 1), ('align_hcenter', 'Centralizar na horizontal', 2), ('align_right', 'Alinhar à direita', 3),
                 ('align_top', 'Alinhar ao topo', 4), ('align_vcenter', 'Centralizar na vertical', 5), ('align_bottom', 'Alinhar à base', 6),
                 ('dist_h', 'Distribuir na horizontal (3 ou mais)', 7), ('dist_v', 'Distribuir na vertical (3 ou mais)', 8)]
        self.align_actions = [self.act(t, lambda i=i: e.do_align(i), None, n, edit=True) for n, t, i in names]
        for key, dx, dy in (('Left', -1, 0), ('Right', 1, 0), ('Up', 0, -1), ('Down', 0, 1)):
            self.act(f'Mover 1 ponto ({key})', lambda dx=dx, dy=dy: e.nudge(dx, dy), key, canvas=True, edit=True)
            self.act(f'Mover 10 pontos ({key})', lambda dx=dx, dy=dy: e.nudge(10 * dx, 10 * dy), 'Shift+' + key, canvas=True, edit=True)
        A['bigger'] = self.act('Aumentar a seleção (10%)', lambda: e.scale_by(1.1), ['>', '.'], edit=True, canvas=True)
        A['smaller'] = self.act('Diminuir a seleção (10%)', lambda: e.scale_by(1 / 1.1), ['<', ','], edit=True, canvas=True)
        A['rot_l'] = self.act('Girar 15° para a esquerda', lambda: e.rotate_by(-15), '[', edit=True, canvas=True)
        A['rot_r'] = self.act('Girar 15° para a direita', lambda: e.rotate_by(15), ']', edit=True, canvas=True)
        A['fit'] = self.act('Ajustar à janela', e.view.fit, 'Ctrl+0', 'fit')
        A['100'] = self.act('Tamanho real (100%)', lambda: e.view.set_zoom(1.0), 'Ctrl+1')
        A['zin'] = self.act('Ampliar', lambda: e.view.zoom_by(1.25), ['Ctrl+=', 'Ctrl++'], 'zoom_in')
        A['zout'] = self.act('Reduzir', lambda: e.view.zoom_by(0.8), 'Ctrl+-', 'zoom_out')
        A['svg'] = self.act('Exportar SVG (vetorial)…', e.svg, 'Ctrl+Shift+S', 'export')
        A['png'] = self.act('Exportar PNG (imagem)…', e.png, 'Ctrl+Shift+E', 'export')
        A['pdf'] = self.act('Exportar PDF (vetorial)…', e.pdf, None, 'export')
        A['import'] = self.act('Importar resultado externo (SVG, PNG, JPG)…', e.import_external, None, 'import')
        A['close'] = self.act('Fechar o editor', self.close, 'Ctrl+W')
        A['style_window'] = self.act('Estilo em janela grande, com prévia…', e.style_window, None, 'style')
        self.tool_group = QActionGroup(self); self.tool_actions = {}
        for key, text, sc, tip in TOOLS:
            a = self.act(text, lambda k=key: self.set_tool(k), sc, key, tip, canvas=True)
            a.setCheckable(True); self.tool_group.addAction(a); self.tool_actions[key] = a

    def build_menus(self):
        A = self.A; mb = self.menuBar()
        m = mb.addMenu('&Arquivo')
        for k in ('svg', 'png', 'pdf'):
            m.addAction(A[k])
        m.addSeparator(); m.addAction(A['import']); m.addSeparator(); m.addAction(A['close'])
        m = mb.addMenu('&Editar')
        m.addAction(A['enable']); m.addSeparator()
        for k in ('undo', 'redo', 'restore'):
            m.addAction(A[k])
        m.addSeparator()
        for k in ('all', 'dup', 'del'):
            m.addAction(A[k])
        m = mb.addMenu('&Objeto')
        for k in ('group', 'ungroup'):
            m.addAction(A[k])
        m.addSeparator()
        for k in ('bigger', 'smaller', 'rot_l', 'rot_r'):
            m.addAction(A[k])
        m.addSeparator()
        for k in ('front', 'raise', 'lower', 'back'):
            m.addAction(A[k])
        sub = m.addMenu('Alinhar e distribuir')
        for i, a in enumerate(self.align_actions):
            if i in (3, 6):
                sub.addSeparator()
            sub.addAction(a)
        self.palette_menu = m.addMenu('Aplicar paleta à seleção')
        for name in G.PALETTES:
            a = self.palette_menu.addAction(name); a.triggered.connect(lambda _=False, n=name: self.editor.apply_palette(n))
        m = mb.addMenu('&Exibir')
        for k in ('fit', '100', 'zin', 'zout'):
            m.addAction(A[k])
        m.addSeparator(); self.panels_menu = m.addMenu('Painéis'); m.addAction(A['style_window'])
        rest = m.addAction('Reorganizar os painéis como no início'); rest.triggered.connect(self.reset_layout)
        m = mb.addMenu('&Ferramentas')
        for a in self.tool_actions.values():
            m.addAction(a)

    def build_toolbars(self):
        A = self.A
        tb = QToolBar('Comandos'); tb.setObjectName('barra_comandos'); tb.setToolButtonStyle(Qt.ToolButtonIconOnly); self.addToolBar(Qt.TopToolBarArea, tb)
        self.enable_btn = QToolButton(); self.enable_btn.setDefaultAction(A['enable']); self.enable_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.enable_btn.setObjectName('Primary'); tb.addWidget(self.enable_btn); tb.addSeparator()
        for k in ('undo', 'redo', 'restore'):
            tb.addAction(A[k])
        tb.addSeparator()
        for k in ('dup', 'del', 'group', 'ungroup'):
            tb.addAction(A[k])
        tb.addSeparator()
        for k in ('front', 'raise', 'lower', 'back'):
            tb.addAction(A[k])
        tb.addSeparator()
        for a in self.align_actions:
            tb.addAction(a)
        tb.addSeparator()
        pal = QToolButton(); pal.setIcon(icon('style')); pal.setToolTip('Aplicar uma paleta às camadas selecionadas, na ordem das camadas')
        pal.setMenu(self.palette_menu); pal.setPopupMode(QToolButton.InstantPopup); tb.addWidget(pal); self.edit_widgets = [pal]
        spacer = QWidget(); spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred); tb.addWidget(spacer)
        tb.addWidget(self.editor.state)
        for k in ('zout',):
            tb.addAction(A[k])
        self.zoom_box = QComboBox(); self.zoom_box.setEditable(True); self.zoom_box.setMinimumWidth(92)
        self.zoom_box.addItems(['Ajustar', '25%', '50%', '75%', '100%', '150%', '200%', '300%', '400%'])
        self.zoom_box.setToolTip('Zoom (digite um valor, por exemplo 130%)'); self.zoom_box.activated.connect(self.zoom_chosen)
        self.zoom_box.lineEdit().returnPressed.connect(self.zoom_chosen); tb.addWidget(self.zoom_box)
        for k in ('zin', 'fit'):
            tb.addAction(A[k])
        tb.addSeparator()
        for k in ('svg', 'png', 'pdf'):
            b = QToolButton(); b.setText(k.upper()); b.setToolTip(A[k].toolTip()); b.clicked.connect(A[k].trigger); tb.addWidget(b)
            self.export_buttons = getattr(self, 'export_buttons', []) + [b]
        tools = QToolBar('Ferramentas'); tools.setObjectName('barra_ferramentas'); tools.setOrientation(Qt.Vertical); tools.setIconSize(QSize(26, 26))
        self.addToolBar(Qt.LeftToolBarArea, tools)
        for i, a in enumerate(self.tool_actions.values()):
            if i == 3:
                tools.addSeparator()
            tools.addAction(a)

    def build_docks(self):
        from style_dialog import StylePanel
        self.style_panel = StylePanel(self.apply_style)
        self.docks = {}
        for key, title, widget, area in [('style', 'Estilo', self.style_panel, Qt.RightDockWidgetArea),
                                         ('props', 'Propriedades', self.editor.props_panel, Qt.RightDockWidgetArea),
                                         ('layers', 'Camadas', self.editor.layers_panel, Qt.RightDockWidgetArea),
                                         ('about', 'Sobre o gráfico', self.editor.info, Qt.RightDockWidgetArea)]:
            d = QDockWidget(title, self); d.setObjectName('painel_' + key); d.setWidget(widget)
            d.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea | Qt.BottomDockWidgetArea)
            d.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable | QDockWidget.DockWidgetClosable)
            self.addDockWidget(area, d); self.docks[key] = d; self.panels_menu.addAction(d.toggleViewAction())
        self.default_layout()

    def default_layout(self):
        d = self.docks
        for k in d:
            d[k].setFloating(False); d[k].show()
        # uma coluna só, com abas (como no Inkscape): cada painel usa a altura inteira
        for k in ('props', 'layers', 'about'):
            self.tabifyDockWidget(d['style'], d[k])
        d['style'].raise_(); self.resizeDocks([d['style']], [440], Qt.Horizontal)

    def reset_layout(self):
        QSettings().remove('editor/paineis'); self.default_layout()

    def build_status(self):
        sb = self.statusBar()
        self.sel_label = QLabel('Nada selecionado'); self.pos_label = QLabel(''); self.zoom_label = QLabel('')
        for w in (self.sel_label, self.pos_label, self.zoom_label):
            w.setMinimumWidth(110); sb.addPermanentWidget(w)

    # ------------------------------------------------------ comportamento
    def open(self, chart=None, panel=None):
        """Mostra a janela do editor (carregando ``chart``, se dado) e, se pedido, o painel ``panel``."""
        if chart is not None and chart is not self.editor.chart:
            self.editor.load(chart)
        if self.isMinimized():
            self.showNormal()
        self.show(); self.raise_(); self.activateWindow()
        if self.fresh_layout:  # tamanhos dos painéis só valem com a janela já visível
            self.fresh_layout = False; self.default_layout()
        if panel in self.docks:
            self.docks[panel].show(); self.docks[panel].raise_()
        self.editor.view.setFocus()

    def chart_loaded(self):
        c = self.editor.chart; an = self.editor.analysis_of(c)
        self.setWindowTitle(f"{c['name']} — Editor de gráficos — GraphoriText" if c else 'Editor de gráficos — GraphoriText')
        kind = (c.get('kind') or (an or {}).get('method_key', 'frequências')) if c else None
        if not (self.applying and c is not None and id(c) == self.panel_chart):  # mudança feita pelo próprio painel: não refaz o painel
            self.style_panel.set_chart(kind if an else None, an, (c or {}).get('style'))
        self.panel_chart = id(c) if c is not None else None
        if c and not an:
            self.docks['props'].raise_()
        self.sync_controls(); self.show_selection(0)

    def apply_style(self, style):
        if self.editor.chart and self.editor.analysis_of(self.editor.chart):
            before = self.editor.chart; self.applying = True
            try:
                self.editor.apply_style(style)
            finally:
                self.applying = False
            if self.editor.chart is before and before.get('style') != style:  # cancelado: o painel volta ao estilo do gráfico
                self.chart_loaded()

    def set_tool(self, key):
        self.tool_actions[key].setChecked(True); self.editor.view.set_tool(key)
        tip = next(t for k, _, _, t in TOOLS if k == key)
        if key in ('text', 'rect', 'ellipse', 'line') and not self.editor.enabled:
            tip += ' Antes, habilite a edição manual.'
        self.statusBar().showMessage(tip)

    def sync_controls(self):
        e = self.editor; on = e.enabled
        for a in self.edit_actions + self.edit_widgets if hasattr(self, 'edit_widgets') else self.edit_actions:
            a.setEnabled(on)
        self.A['enable'].setEnabled(bool(e.chart) and not on)
        self.A['enable'].setText('Edição manual habilitada' if on else 'Habilitar edição manual…')
        for k in ('svg', 'png', 'pdf'):
            self.A[k].setEnabled(bool(e.chart))
        for b in getattr(self, 'export_buttons', []):
            b.setEnabled(bool(e.chart))

    def show_selection(self, n):
        self.sel_label.setText('Nada selecionado' if not n else (f'{n} camada selecionada' if n == 1 else f'{n} camadas selecionadas'))

    def show_zoom(self, z):
        self.zoom_label.setText(f'Zoom {round(z * 100)}%'); self.zoom_box.setEditText(f'{round(z * 100)}%')

    def show_pos(self, x, y):
        self.pos_label.setText(f'X {x:.0f}  Y {y:.0f}')

    def zoom_chosen(self, *_):
        t = self.zoom_box.currentText().strip().replace('%', '').replace(',', '.')
        if t.lower().startswith('ajust'):
            self.editor.view.fit(); return
        try:
            self.editor.view.set_zoom(float(t) / 100)
        except ValueError:
            pass
        self.editor.view.setFocus()

    def closeEvent(self, event):
        st = QSettings(); st.setValue('editor/geometria', self.saveGeometry()); st.setValue('editor/paineis', self.saveState())
        super().closeEvent(event)
