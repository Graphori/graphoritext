"""Tela "Gráficos": lista dos gráficos do projeto e prévia. A edição acontece numa janela própria
(``editor_window.EditorWindow``), organizada como os programas de desenho."""
from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QSizePolicy, QSplitter, QVBoxLayout, QWidget)

from ui_common import heading, button


class ChartsPage(QWidget):
    def __init__(self, window):
        super().__init__(); self.window = window; self.syncing = False; self.image = None; self.thumbs = {}
        lay = QVBoxLayout(self)
        lay.addWidget(heading('Gráficos', 'Cada análise gera seus gráficos. Escolha um na lista para ver a prévia; '
                              '<b>Abrir no editor</b> abre a janela de edição (modelos de estilo, cores, camadas e ferramentas de desenho). '
                              'Editar a aparência nunca muda os números da análise.'))
        split = QSplitter(); lay.addWidget(split, 1); self.split = split
        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget(); self.list.setIconSize(QSize(96, 68)); self.list.setSpacing(2); self.list.setWordWrap(True)
        self.list.currentRowChanged.connect(self.pick); self.list.itemDoubleClicked.connect(lambda _it: self.open_editor())
        ll.addWidget(self.list, 1)
        ll.addWidget(button('Importar gráfico externo…', lambda: self.window.editor.import_external(),
                            'Traz um SVG, PNG ou JPG feito em outro programa (por exemplo, o IRaMuTeQ) para editar aqui'))
        left.setMinimumWidth(240); split.addWidget(left)
        right = QWidget(); rl = QVBoxLayout(right); rl.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout(); rl.addLayout(bar)
        self.open_btn = QPushButton('Abrir no editor'); self.open_btn.setObjectName('Primary'); self.open_btn.clicked.connect(self.open_editor)
        self.open_btn.setToolTip('Abre a janela de edição do gráfico (também com duplo clique na lista)'); bar.addWidget(self.open_btn)
        self.style_btn = button('Estilo e modelo…', lambda: self.open_editor('style'),
                                'Modelos prontos (Nature, Science, Lancet, minimalista, escuro, IRaMuTeQ clássico…) e todos os ajustes de aparência')
        bar.addWidget(self.style_btn)
        self.tables_btn = button('Ver tabelas (p)', self.show_tables, 'Abre em Resultados as tabelas desta análise (valores, p, listas por modalidade)')
        bar.addWidget(self.tables_btn); bar.addStretch()
        self.state = QLabel(); self.state.setObjectName('Badge'); bar.addWidget(self.state)
        self.exports = []
        for text, fn in [('Exportar SVG', 'svg'), ('PNG', 'png'), ('PDF', 'pdf')]:
            b = button(text, lambda _=False, f=fn: getattr(self.window.editor, f)()); bar.addWidget(b); self.exports.append(b)
        self.preview = QLabel('Nenhum gráfico ainda.'); self.preview.setAlignment(Qt.AlignCenter); self.preview.setMinimumSize(320, 240)
        self.preview.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.preview.setStyleSheet('background:#D5DBE1; border-radius:6px;'); rl.addWidget(self.preview, 1)
        self.info = QLabel(); self.info.setObjectName('Muted'); self.info.setWordWrap(True); rl.addWidget(self.info)
        split.addWidget(right); split.setSizes([300, 1000])
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(250); self.timer.timeout.connect(self.refresh)
        ed = window.editor; ed.loaded.connect(self.timer.start); ed.edited.connect(self.timer.start)

    def sync(self):
        p = self.window.project
        if self.window.editor.chart is None and p.data['charts']:
            self.window.editor.load(p.data['charts'][-1])
        self.refresh()

    def refresh(self):
        from editor import render_elements
        charts = self.window.project.data['charts']; cur = self.window.editor.chart
        self.syncing = True; self.list.clear()
        for c in charts:
            it = QListWidgetItem(c['name'] + ('\n• editado à mão' if c.get('manual_edit') else ''))
            stamp = (id(c['edited']), len(c['edited']), c.get('edited_at'))
            if self.thumbs.get(id(c), (None,))[0] != stamp:  # miniatura só é redesenhada quando o gráfico muda
                try:
                    img = render_elements(c['edited'], 192, self.window.project.data.get('assets', {}))
                    self.thumbs[id(c)] = (stamp, QIcon(QPixmap.fromImage(img)))
                except Exception:
                    self.thumbs[id(c)] = (stamp, QIcon())
            it.setIcon(self.thumbs[id(c)][1])
            self.list.addItem(it)
        if cur is not None and cur in charts:
            self.list.setCurrentRow(charts.index(cur))
        self.syncing = False
        has = cur is not None
        for w in [self.open_btn] + self.exports:
            w.setEnabled(has)
        self.style_btn.setEnabled(bool(self.window.editor.analysis_of(cur))); self.tables_btn.setEnabled(bool(self.window.editor.analysis_of(cur)))
        self.state.setText(('Versão editada' if cur.get('manual_edit') else 'Original') if has else 'Sem gráfico')
        self.image = render_elements(cur['edited'], 1600, self.window.project.data.get('assets', {})) if has else None
        self.show_image()
        self.info.setText(self.window.editor.describe(cur).replace('\n', ' • ') if has else
                          'Execute uma análise (Escolher análise) ou importe um gráfico externo.')

    def show_image(self):
        if self.image is None:
            self.preview.setPixmap(QPixmap()); self.preview.setText('Nenhum gráfico ainda.'); return
        pm = QPixmap.fromImage(self.image)
        self.preview.setPixmap(pm.scaled(self.preview.size() - QSize(24, 24), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event); self.show_image()

    def pick(self, row):
        charts = self.window.project.data['charts']
        if not self.syncing and 0 <= row < len(charts) and charts[row] is not self.window.editor.chart:
            self.window.editor.load(charts[row])

    def show_tables(self):
        an = self.window.editor.analysis_of(self.window.editor.chart)
        if an:
            tab = {'especificidades': 'Listas por modalidade (p)', 'chd': 'Perfis (χ²)', 'nucleo': 'Associações ao núcleo'}.get(an.get('method_key'))
            self.window.go('results'); self.window.results.select_analysis(an['id'], tab)

    def open_editor(self, panel=None):
        if self.window.editor.chart is not None:
            self.window.editor_window.open(self.window.editor.chart, panel)
