"""Componentes de interface compartilhados (exportação, painéis paginados, diálogos)."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QTableView, QFileDialog,
                               QMessageBox, QFrame, QDialog, QDialogButtonBox, QPlainTextEdit, QComboBox, QApplication,
                               QAbstractItemView, QHeaderView)

from core import XLSX_CELL_LIMIT
from tables import PagedModel

FORMATS = 'CSV (*.csv);;Excel (*.xlsx);;TXT tabulado (*.txt)'


def heading(text, sub='', level='H1'):
    box = QWidget(); lay = QVBoxLayout(box); lay.setContentsMargins(0, 0, 0, 4); lay.setSpacing(2)
    t = QLabel(text); t.setObjectName(level); lay.addWidget(t)
    if sub:
        s = QLabel(sub); s.setObjectName('Muted'); s.setWordWrap(True); lay.addWidget(s)
    return box


def card():
    f = QFrame(); f.setObjectName('Card'); lay = QVBoxLayout(f); lay.setContentsMargins(14, 12, 14, 12); lay.setSpacing(8)
    return f, lay


def primary(text, fn=None):
    b = QPushButton(text); b.setObjectName('Primary')
    if fn:
        b.clicked.connect(fn)
    return b


def button(text, fn=None, tip=''):
    b = QPushButton(text)
    if fn:
        b.clicked.connect(fn)
    if tip:
        b.setToolTip(tip)
    return b


def xlsx_overflow(columns, rows):
    return any(isinstance(r.get(c), str) and len(r.get(c)) > XLSX_CELL_LIMIT for r in rows for c in columns)


LABELS = {'vocab': 'vocabulário', 'stats': 'dados gerais', 'logs': 'log dos processos', 'decisions': 'decisões',
          'revisions': 'revisões', 'corpus': 'corpus'}


def export_rows(window, columns, rows, name, title='Exportar tabela', about=None):
    """Exportação integral (CSV/XLSX/TXT) em segundo plano. Nunca trunca."""
    path, _ = QFileDialog.getSaveFileName(window, title, name + '.csv', FORMATS)
    if not path:
        return
    cols = list(columns); snapshot = [{c: r.get(c, '') for c in cols} for r in rows]; policy = 'bloquear'
    if path.lower().endswith('.xlsx') and xlsx_overflow(cols, snapshot):
        box = QMessageBox(window); box.setWindowTitle('Limite do Excel')
        box.setText('Há células com mais de 32.767 caracteres, o limite do formato XLSX.\n\n'
                    'Para preservar o conteúdo integral, exporte em CSV ou TXT. Como alternativa explícita, '
                    'o texto pode ser dividido em colunas de continuação ("Texto (parte 2)" …), registradas numa aba Leia-me.')
        csvb = box.addButton('Salvar como CSV', QMessageBox.AcceptRole)
        split = box.addButton('Dividir em colunas de continuação', QMessageBox.ActionRole)
        box.addButton(QMessageBox.Cancel); box.exec()
        if box.clickedButton() is csvb:
            path = path[:-5] + '.csv'
        elif box.clickedButton() is split:
            policy = 'dividir'
        else:
            return
    # Tabelas grandes em XLSX vão para processo separado (openpyxl é Python puro e
    # disputaria a vez com a interface); CSV/TXT pequenos ficam numa thread.
    import engines
    from pathlib import Path
    size = sum(len(str(v)) for r in snapshot for v in r.values())
    if path.lower().endswith('.xlsx') and len(snapshot) > 15000:
        size = max(size, engines.PROCESS_THRESHOLD)
    fmt = Path(path).suffix.lstrip('.').upper()
    label = LABELS.get(name, name.replace('_', ' '))
    about = list(about or []) + [('Colunas', ', '.join(cols)), ('Linhas', f'{len(snapshot):,}'.replace(',', '.')),
                                 ('Gerado por', 'GraphoriText — texto integral, sem prévias nem truncamento')]

    def done(_):
        n = f'{len(snapshot):,}'.replace(',', '.')
        window.statusBar().showMessage(f'{label.capitalize()} exportado: {n} linhas em {fmt} • {path}', 10000)
        exported_dialog(window, label, n, path, about, fmt == 'XLSX')
    window.run_engine('core', 'export_table', (path, cols, snapshot), done, f'Exportando {label} em {fmt}',
                      kwargs=dict(xlsx_policy=policy, about=about), size=size)


def open_path(path):
    import os
    import subprocess
    import sys
    try:
        if os.name == 'nt':
            os.startfile(str(path))  # noqa: S606 — abre no programa padrão do Windows
        else:
            subprocess.Popen(['xdg-open' if sys.platform != 'darwin' else 'open', str(path)])
    except Exception as exc:
        QMessageBox.warning(None, 'Abrir', f'Não foi possível abrir: {exc}')


def exported_dialog(window, label, n, path, about, has_readme):
    """Confirmação clara do que foi gravado e do que fazer em seguida (não bloqueia a janela)."""
    from pathlib import Path
    box = QMessageBox(window); box.setWindowTitle('Exportação concluída'); box.setIcon(QMessageBox.Information)
    lines = [f'<b>{label.capitalize()} exportado com sucesso.</b>', f'{n} linhas gravadas em:<br><code>{path}</code>', '']
    lines += [f'<b>{k}:</b> {v}' for k, v in about if k not in ('Gerado por',)][:6]
    if has_readme:
        lines += ['', 'A aba <b>Leia-me</b> do arquivo repete esta explicação.']
    box.setText('<br>'.join(lines))
    open_file = box.addButton('Abrir arquivo', QMessageBox.AcceptRole)
    open_dir = box.addButton('Abrir pasta', QMessageBox.ActionRole)
    box.addButton('Fechar', QMessageBox.RejectRole)
    box.buttonClicked.connect(lambda b: open_path(path) if b is open_file else open_path(Path(path).parent) if b is open_dir else None)
    box.setModal(False); box.open(); window._export_box = box
    return box


class PagedPanel(QWidget):
    """Tabela paginada com busca, navegação e exportação (completa/filtrada/página)."""

    def __init__(self, window, columns, rows, name, check_column=None, check_values=(True, False), editable=(),
                 on_change=None, page_size=500, widths=None, importer=None, row_actions=None):
        super().__init__(); self.window = window; self.name = name
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.bar = QHBoxLayout(); lay.addLayout(self.bar)
        self.search = QLineEdit(); self.search.setPlaceholderText('Pesquisar na lista completa…'); self.search.setClearButtonEnabled(True)
        self.bar.addWidget(self.search, 2)
        self.model = PagedModel(columns, rows, check_column, check_values, editable, on_change, page_size, self)
        self.table = QTableView(); self.table.setModel(self.model); self.table.setSortingEnabled(True)
        self.table.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder)
        self.table.setAlternatingRowColors(True); self.table.setWordWrap(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows); self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.verticalHeader().setDefaultSectionSize(28); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setResizeContentsPrecision(0); self.table.horizontalHeader().setResizeContentsPrecision(0)
        for j, c in enumerate(columns):
            self.table.setColumnWidth(j, (widths or {}).get(c, 280 if c in ('Termo', 'Forma', 'Evidência', 'Palavra') else 105))
        lay.addWidget(self.table, 1)
        nav = QHBoxLayout(); lay.addLayout(nav)
        self.prev = button('◀', lambda: self.model.set_page(self.model.page - 1), 'Página anterior')
        self.next = button('▶', lambda: self.model.set_page(self.model.page + 1), 'Próxima página')
        self.info = QLabel(); self.info.setObjectName('Muted')
        nav.addWidget(self.prev); nav.addWidget(self.next); nav.addWidget(self.info, 1)
        self.scope = QComboBox(); self.scope.addItems(['Lista completa', 'Resultado do filtro', 'Linhas selecionadas']); self.scope.setToolTip('O que exportar')
        nav.addWidget(self.scope); nav.addWidget(button('Exportar…', self.export, 'Exportar em CSV, XLSX ou TXT (conteúdo integral)'))
        if importer:
            self.import_btn = button('Importar…', importer, 'Trazer de volta uma planilha exportada e editada fora do programa '
                                                           '(XLSX, CSV ou TXT). Você confere a prévia antes de aplicar.')
            nav.addWidget(self.import_btn)
        if row_actions:
            self.set_row_actions(row_actions)
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(250)
        self.timer.timeout.connect(lambda: self.model.set_filter(self.search.text(), self.model.predicate))
        self.search.textChanged.connect(lambda: self.timer.start())
        self.model.pageChanged.connect(self.update_info); self.update_info()

    def set_row_actions(self, actions):
        """Menu do botão direito na tabela: as mesmas ações dos botões de decisão (úteis com os controles ocultos)."""
        from PySide6.QtWidgets import QMenu
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)

        def menu(pos):
            m = QMenu(self.table)
            for label, fn in actions:
                if label is None:
                    m.addSeparator(); continue
                m.addAction(label, fn)
            m.exec(self.table.viewport().mapToGlobal(pos))
        self.table.customContextMenuRequested.connect(menu)

    def update_info(self):
        m = self.model
        self.info.setText(f'{len(m.view):,} de {len(m.all):,} itens • página {m.page + 1}/{m.pages()}'.replace(',', '.'))
        self.prev.setEnabled(m.page > 0); self.next.setEnabled(m.page < m.pages() - 1)

    def selected_records(self):
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        return [self.model.record(r) for r in rows]

    def export(self):
        s = self.scope.currentIndex()
        rows = self.model.all if s == 0 else self.model.visible_records() if s == 1 else self.selected_records()
        cols = [c for c in self.model.columns]
        about = None
        if hasattr(self.window, 'table_about'):  # explicação das colunas (aba Leia-me), quando houver
            about = self.window.table_about(self.name, self.scope.currentText(), '') or None
        export_rows(self.window, cols, rows, self.name, about=about)


class PromptDialog(QDialog):
    """Mostra um prompt para uso manual em serviço externo, com aviso."""

    def __init__(self, parent, title, instruction, prompt):
        super().__init__(parent); self.setWindowTitle(title); fit_window(self, 900, 680)
        lay = QVBoxLayout(self)
        info = QLabel(instruction); info.setWordWrap(True); lay.addWidget(info)
        text = QPlainTextEdit(prompt); text.setReadOnly(True); lay.addWidget(text, 1)
        row = QHBoxLayout(); lay.addLayout(row)
        copy = primary('Copiar prompt'); row.addWidget(copy); row.addStretch()
        close = button('Fechar', self.accept); row.addWidget(close)
        self.status = QLabel(); row.insertWidget(1, self.status)
        copy.clicked.connect(lambda: (QApplication.clipboard().setText(prompt), self.status.setText('Prompt copiado. Nada foi enviado pelo GraphoriText.')))


class TextDialog(QDialog):
    def __init__(self, parent, title, text, editable=False):
        super().__init__(parent); self.setWindowTitle(title); fit_window(self, 950, 700)
        lay = QVBoxLayout(self); self.editor = QPlainTextEdit(); self.editor.setPlainText(text); self.editor.setReadOnly(not editable)
        lay.addWidget(self.editor)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel if editable else QDialogButtonBox.Close)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); lay.addWidget(buttons)


class GuideBar(QFrame):
    """Faixa "Próxima etapa": diz onde o usuário está e o que fazer agora."""

    def __init__(self):
        super().__init__(); self.setObjectName('Guide'); self.fn = None
        lay = QHBoxLayout(self); lay.setContentsMargins(12, 8, 10, 8); lay.setSpacing(12)
        self.text = QLabel(); self.text.setWordWrap(True); self.text.setTextFormat(Qt.RichText); lay.addWidget(self.text, 1)
        self.button = primary(''); self.button.clicked.connect(lambda: self.fn and self.fn()); lay.addWidget(self.button, 0, Qt.AlignVCenter)

    suppressed = False  # modo "Ampliar planilha": a faixa fica oculta mesmo quando o texto muda

    def set(self, text, button=None, fn=None):
        self.text.setText(text); self.fn = fn
        self.button.setVisible(bool(button and fn)); self.button.setText(button or '')
        self.setVisible(bool(text) and not self.suppressed)


def fit_window(win, width, height, dialog=True):
    """Tamanho inicial que cabe na área útil da tela (descontada a barra de
    tarefas), centralizado; diálogos ganham minimizar, maximizar e fechar."""
    from PySide6.QtGui import QGuiApplication
    if dialog:
        win.setWindowFlags(Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint | Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint)
        win.setSizeGripEnabled(True) if hasattr(win, 'setSizeGripEnabled') else None
    screen = (win.parentWidget().screen() if win.parentWidget() else None) or QGuiApplication.primaryScreen()
    if screen is None:
        win.resize(width, height); return
    area = screen.availableGeometry()
    w = min(width, int(area.width() * 0.96)); h = min(height, int(area.height() * 0.92))
    win.resize(w, h)
    win.move(area.x() + (area.width() - w) // 2, area.y() + max(0, (area.height() - h) // 2 - 10))


class StopwordDialog(QDialog):
    """Ver, trocar ou restaurar a lista de palavras vazias (stopwords) do projeto."""

    def __init__(self, window):
        super().__init__(window); self.window = window
        self.setWindowTitle('Lista de palavras vazias (stopwords)'); fit_window(self, 640, 600)
        import stopwords as S
        lay = QVBoxLayout(self)
        info = QLabel('Estas palavras são apenas <b>indicadas</b> para possível remoção, na escolha de palavras de cada análise — '
                      'depois de definidos os compostos e feita a indicação de possíveis erros de redação. Nada é apagado do corpus. '
                      'Negações (não, nunca, nem, not…) começam mantidas, com aviso.')
        info.setWordWrap(True); info.setObjectName('Guide'); lay.addWidget(info)
        self.status = QLabel(); self.status.setWordWrap(True); lay.addWidget(self.status)
        self.text = QPlainTextEdit(); self.text.setReadOnly(True); lay.addWidget(self.text, 1)
        row = QHBoxLayout(); lay.addLayout(row)
        row.addWidget(button('Carregar outra lista…', self.load, 'TXT com uma palavra por linha (linhas iniciadas por # são ignoradas) '
                                                                     'ou planilha XLSX/CSV com a coluna Palavra (ou a primeira coluna).'))
        row.addWidget(button('Voltar à lista padrão', self.reset)); row.addStretch(); row.addWidget(button('Fechar', self.accept))
        self.S = S; self.refresh()

    def refresh(self):
        p = self.window.project; sw = self.S.ensure_list(p)
        self.status.setText(f"Idioma do corpus: <b>{self.S.language_label(p.data.get('language'))}</b> • lista: <b>{sw['source']}</b> "
                            f"({len(sw['words']):,} palavras)".replace(',', '.'))
        self.text.setPlainText('\n'.join(sw['words']))

    def load(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Lista de stopwords', '', 'Listas (*.txt *.xlsx *.xlsm *.csv *.tsv);;Texto (*.txt);;Planilhas (*.xlsx *.csv)')
        if not path:
            return
        from pathlib import Path
        words = self.S.read_list(path)
        if not words:
            QMessageBox.warning(self, 'Lista vazia', 'O arquivo não tem palavras.'); return
        p = self.window.project; p.data['stopwords'] = dict(source=Path(path).name, words=words)
        p.log('Trocar lista de stopwords', f'{Path(path).name}: {len(words)} palavras')
        p.decide('Lista de palavras vazias', f'Lista {Path(path).name} ({len(words)} palavras) escolhida pelo pesquisador.', 'Registro automático')
        self.window.changed(text=False); self.refresh()

    def reset(self):
        p = self.window.project; p.data['stopwords'] = self.S.default_list()
        p.log('Restaurar lista de stopwords padrão', p.data['stopwords']['source']); self.window.changed(text=False); self.refresh()


# ------------------------------------------------------------ espaço para a planilha
def _item_widgets(item):
    w = item.widget()
    if w is not None:
        return [w]
    lay = item.layout(); out = []
    if lay is not None:
        for i in range(lay.count()):
            out += _item_widgets(lay.itemAt(i))
    return out


class SpaceControls:
    """Botões "Ampliar planilha" e "Contexto" de uma tela.

    Ampliar esconde o título, a faixa Próxima etapa, os quadros de parâmetros e as barras de decisão,
    deixando a planilha ocupar quase toda a tela; tudo volta com um clique (ou F11). As escolhas e o
    tamanho das divisórias ficam salvos por tela.
    """

    def __init__(self, key, page, host, keep=(), extra=(), ctx=None, splitters=(), guide=None):
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QToolButton
        self.key = key; self.guide = guide; self.ctx = ctx; self.settings = QSettings()
        keep = [k for k in keep if k is not None]
        self.hide = []
        lay = page.layout()
        for i in range(lay.count()):
            ws = _item_widgets(lay.itemAt(i))
            if any(w is k or w.isAncestorOf(k) for w in ws for k in keep):
                continue
            self.hide += ws
        self.hide += [w for w in extra if w is not None]
        self.btn = QToolButton(); self.btn.setCheckable(True); self.btn.setObjectName('SpaceToggle')
        self.btn.setToolTip('Esconde título, orientações, parâmetros e botões de decisão para a planilha ocupar a tela. '
                            'Clique de novo (ou F11) para mostrar. As decisões continuam no botão direito do mouse sobre a planilha.')
        self.btn.toggled.connect(self.apply); host.addWidget(self.btn)
        self.cbtn = None
        if ctx is not None:
            self.cbtn = QToolButton(); self.cbtn.setCheckable(True); self.cbtn.setChecked(True); self.cbtn.setText('Contexto')
            self.cbtn.setToolTip('Mostra ou esconde o painel de ocorrências no contexto, à direita.')
            self.cbtn.toggled.connect(lambda on: (ctx.setVisible(on), self.settings.setValue(f'layout/{key}/contexto', on))); host.addWidget(self.cbtn)
        self.splitters = []
        for name, sp in splitters:
            st = self.settings.value(f'layout/{key}/{name}')
            if st is not None:
                sp.restoreState(st)
            sp.splitterMoved.connect(lambda *_a, n=name, s=sp: self.settings.setValue(f'layout/{key}/{n}', s.saveState()))
            self.splitters.append(sp)
        on = str(self.settings.value(f'layout/{key}/ampliar', 'false')).lower() == 'true'
        self.btn.setChecked(on); self.apply(on)
        if self.cbtn is not None:
            cv = str(self.settings.value(f'layout/{key}/contexto', 'true')).lower() != 'false'
            self.cbtn.setChecked(cv); ctx.setVisible(cv)

    def apply(self, on):
        self.btn.setText('Mostrar controles' if on else 'Ampliar planilha')
        for w in self.hide:
            if w is self.guide:
                continue
            w.setVisible(not on)
        if self.guide is not None:
            self.guide.suppressed = on; self.guide.setVisible((not on) and bool(self.guide.text.text()))
        self.settings.setValue(f'layout/{self.key}/ampliar', on)

    def toggle(self):
        self.btn.setChecked(not self.btn.isChecked())
