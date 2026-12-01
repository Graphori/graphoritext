"""GraphoriText — executar: python app.py."""
import copy
import json
import re
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QStandardPaths, QThreadPool, QSettings, QByteArray
from PySide6.QtGui import QIcon, QPixmap, QAction, QKeySequence, QShortcut, QColor, QFont, QPainter
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QStackedWidget, QLineEdit,
                               QSplitter, QTextEdit, QFileDialog, QMessageBox, QInputDialog, QComboBox, QLabel, QHeaderView,
                               QAbstractItemView, QDialog, QDialogButtonBox, QTreeWidget, QTreeWidgetItem, QProgressBar, QFrame, QScrollArea)

import analysis as A
import graphics as G
from core import Project, VERSION, LEGACY, now, import_corpus, lexical_summary, atomic_json, UID, local_time
from editor import ChartEditor
from editor_window import EditorWindow
from page_graficos import ChartsPage
from jobs import Job, ProcessJob
import engines
from page_analise import AnalysisPage, ResultsPage, TermSelectionDialog, METHODS
from page_entrada import HomePage, ImportWizard, FichasDialog, convert_fichas, enumerate_pdfs
from page_preparo import CompoundsPage, NormalizationPage, VerifyPage
from sheet_view import SheetView
from tables import TableModel, TableProxy, preview
from theme import stylesheet, THEMES, colors, theme_name, DEFAULT_THEME
from ui_common import heading, button, primary, export_rows, PagedPanel, GuideBar, fit_window
from guide import guide as guide_text

ASSETS = Path(__file__).resolve().parent / 'assets'

NAV = [('Projeto', [('home', 'Início')]),
       ('Dados', [('corpus', 'Corpus (tabela)')]),
       ('Preparação', [('compounds', 'Compostos'), ('normalization', 'Erros e variantes'), ('verify', 'Verificar e exportar')]),
       ('Consulta', [('vocab', 'Vocabulário'), ('kwic', 'Concordância'), ('stats', 'Dados gerais')]),
       ('Análise', [('analysis', 'Escolher análise'), ('results', 'Resultados')]),
       ('Apresentação', [('charts', 'Gráficos')]),
       ('Documentação', [('logs', 'Log dos processos'), ('decisions', 'Decisões metodológicas'), ('revisions', 'Revisões do corpus')])]


# Colunas de qualidade da AFC: contribuição de cada elemento ao fator (%) e cos² (qualidade da representação)
GROUP_COLUMNS = ['Grupo', 'Modalidade', 'Na_modalidade', 'Total', 'Esperado', 'Percentual', 'Especificidade', 'p', 'Situação', 'Palavras']
AFC_QUALITY = ['Ctr1', 'Ctr2', 'Ctr3', 'Cos2_1', 'Cos2_2', 'Cos2_3']


class WatermarkStack(QStackedWidget):
    """Contêiner das telas com o sunburst da Graphori ao fundo (aparece nos espaços livres, atrás de cartões e tabelas)."""

    def __init__(self):
        super().__init__(); self.opacity = 0.32

    def paintEvent(self, event):
        super().paintEvent(event)
        side = int(min(self.width() * 0.55, self.height() * 0.8))
        if side < 120:
            return
        pm = svg_pixmap(ASSETS / 'marca_dagua.svg', side)
        if pm.isNull():
            return
        size = pm.deviceIndependentSize()
        painter = QPainter(self); painter.setOpacity(self.opacity)
        painter.drawPixmap(int(self.width() - size.width() - 30), int(self.height() - size.height() - 20), pm); painter.end()


class KwicPage(QWidget):
    def __init__(self, window):
        super().__init__(); self.window = window
        lay = QVBoxLayout(self)
        lay.addWidget(heading('Concordância', 'Busca integral solicitada: procura a palavra ou expressão em todos os textos completos e mostra cada ocorrência no contexto.'))
        row = QHBoxLayout(); lay.addLayout(row)
        self.query = QLineEdit(); self.query.setPlaceholderText('Palavra ou expressão (ex.: saúde da família)'); self.query.returnPressed.connect(self.search)
        self.base = QComboBox(); self.base.addItems(['Base de trabalho (texto atual)', 'Corpus ativo das análises'])
        row.addWidget(self.query, 1); row.addWidget(self.base); row.addWidget(primary('Buscar no texto integral', self.search))
        self.info = QLabel(); self.info.setObjectName('Muted'); lay.addWidget(self.info)
        self.panel = PagedPanel(window, ['ID', 'Esquerda', 'Ocorrência', 'Direita', 'Posição'], [], 'concordancia', widths={'Esquerda': 330, 'Ocorrência': 150, 'Direita': 330})
        lay.addWidget(self.panel, 1)

    def search(self):
        from preparation import contexts
        q = self.query.text().strip()
        if not q:
            return
        rows = self.window.project.data['rows'] if self.base.currentIndex() == 0 else self.window.project.effective_rows()

        def done(res):
            self.panel.model.set_rows(res['hits'])
            self.info.setText(f"“{q}”: {res['total']} ocorrência(s) em {res['texts']} texto(s)" + (f" (mostrando {len(res['hits'])})" if res['total'] > len(res['hits']) else ''))
        self.window.run_job(lambda progress, cancel: contexts(rows, q, limit=20000, cancel=cancel), done, 'Buscando no texto integral', cancellable=True)

    def sync(self):
        pass


class MainWindow(QMainWindow):
    def __init__(self, check_recovery=True):
        super().__init__()
        self.project = Project(); self.path = None; self.dirty = False; self.revision = 0; self.auto_revision = -1
        self.auto_running = False; self.jobs = set(); self.lex_running = False; self.lex_callbacks = []; self.busy = False
        self.table_stamps = {}; self.edit_history = []; self.edit_redo = []; self.history_rows = None
        self.pool = QThreadPool(self); self.pool.setMaxThreadCount(3)
        # Troca de GIL mais frequente: a interface recupera a vez mais rápido
        # quando uma tarefa Python intensiva roda em segundo plano (medido).
        sys.setswitchinterval(0.001)
        self.settings = QSettings()  # organização e nome vêm do QApplication (main): testes e capturas usam outro lugar
        self.setWindowIcon(QIcon(str(ASSETS / 'logo.png'))); self.setWindowTitle(f'GraphoriText {VERSION}'); fit_window(self, 1480, 920, dialog=False)
        self.recovery = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)) / 'recovery.graphoritext'
        self.build_menu()
        root = QWidget(); self.setCentralWidget(root); outer = QVBoxLayout(root); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        header = QFrame(); header.setObjectName('Header'); hl = QHBoxLayout(header); hl.setContentsMargins(12, 6, 12, 6); outer.addWidget(header)
        self.brand = QLabel(); self.brand.setToolTip(f'GraphoriText {VERSION}'); hl.addWidget(self.brand)  # logo (versão clara no tema escuro)
        self.title = QLabel(''); self.title.setObjectName('H2'); self.title.setMaximumWidth(330); self.title.setMinimumWidth(80); hl.addWidget(self.title, 1)
        self.base_badge = QLabel(); self.base_badge.setObjectName('Badge'); self.base_badge.setMaximumWidth(360); self.base_badge.setMinimumWidth(60); hl.addWidget(self.base_badge, 1)
        self.pending_badge = QPushButton(); self.pending_badge.setObjectName('BadgeWarn'); self.pending_badge.setCursor(Qt.PointingHandCursor)
        self.pending_badge.clicked.connect(self.show_pending); hl.addWidget(self.pending_badge); hl.addStretch()
        self.pending_badge.setMinimumWidth(40)
        for text, fn in [('Importar', lambda: self.import_material()), ('Abrir', self.open_project), ('Salvar', self.save)]:
            hl.addWidget(button(text, fn))
        self.theme = QComboBox(); self.theme.addItems(list(THEMES)); self.theme.setToolTip('Tema da interface'); self.theme.setMaximumWidth(190); hl.addWidget(self.theme)
        split = QSplitter(); outer.addWidget(split, 1)
        nav_panel = QWidget(); nav_panel.setObjectName('NavPanel'); nav_panel.setAttribute(Qt.WA_StyledBackground, True)
        nl = QVBoxLayout(nav_panel); nl.setContentsMargins(0, 0, 0, 0); nl.setSpacing(0)
        self.nav = QTreeWidget(); self.nav.setObjectName('Nav'); self.nav.setHeaderHidden(True); self.nav.setIndentation(14)
        self.nav.setRootIsDecorated(False); self.nav.setItemsExpandable(False)
        self.nav_items = {}; self.keys = []
        for group, items in NAV:
            g = QTreeWidgetItem([group.upper()]); g.setFlags(Qt.ItemIsEnabled); f = g.font(0); f.setBold(True); f.setPointSize(7); f.setLetterSpacing(QFont.PercentageSpacing, 108); g.setFont(0, f)
            self.nav.addTopLevelItem(g)
            for key, label in items:
                it = QTreeWidgetItem([label]); it.setData(0, Qt.UserRole, key); g.addChild(it); self.nav_items[key] = it; self.keys.append(key)
        self.nav.expandAll(); nl.addWidget(self.nav, 1)
        ghosts = QHBoxLayout(); ghosts.setContentsMargins(10, 8, 10, 14); ghosts.setSpacing(8); ghosts.addStretch()
        for color in ('yellow', 'blue', 'pink', 'green'):
            pm = svg_pixmap(ASSETS / 'ghosts' / f'{color}.svg', 34)
            if not pm.isNull():
                lab = QLabel(); lab.setPixmap(pm); lab.setStyleSheet('background: transparent;'); ghosts.addWidget(lab)
        ghosts.addStretch(); nl.addLayout(ghosts)
        nav_panel.setMinimumWidth(205); nav_panel.setMaximumWidth(260); split.addWidget(nav_panel)
        self.stack = WatermarkStack(); split.addWidget(self.stack); split.setSizes([215, 1260]); split.setChildrenCollapsible(False); split.setHandleWidth(1)
        self.page_widgets = {}; self.pages = {}
        self.home = HomePage(self)
        home_scroll = QScrollArea(); home_scroll.setWidgetResizable(True); home_scroll.setFrameShape(QFrame.NoFrame); home_scroll.setWidget(self.home)
        home_scroll.setStyleSheet('QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }')
        self.add_page('home', home_scroll)  # rola em telas baixas em vez de forçar a altura da janela
        self.make_table('corpus', editable=True)
        self.compounds = CompoundsPage(self); self.add_page('compounds', self.compounds)
        self.preparation = self.compounds  # compatibilidade 0.4
        self.normalization = NormalizationPage(self); self.add_page('normalization', self.normalization)
        self.verify = VerifyPage(self); self.add_page('verify', self.verify)
        self.make_table('vocab'); self.kwic = KwicPage(self); self.add_page('kwic', self.kwic); self.make_table('stats')
        self.analysis_page = AnalysisPage(self); self.add_page('analysis', self.analysis_page)
        self.results = ResultsPage(self); self.add_page('results', self.results)
        # gráficos: a tela mostra a lista e a prévia; a edição acontece numa janela própria (estilo Inkscape/BioRender)
        self.editor = ChartEditor(self); self.editor_window = EditorWindow(self, self.editor)
        self.charts_page = ChartsPage(self); self.add_page('charts', self.charts_page)
        self.make_table('logs'); self.make_table('decisions'); self.make_table('revisions')
        # Faixa "Próxima etapa" logo abaixo do título de cada tela.
        self.guides = {}
        for key, page in self.page_widgets.items():
            if key != 'home' and page.layout() is not None:
                bar = GuideBar(); page.layout().insertWidget(1, bar); self.guides[key] = bar
        self.install_space_controls()
        self.nav.currentItemChanged.connect(self.nav_changed)
        # Indicador discreto de atividade no rodapé: nome da tarefa, barra fina e
        # percentual. Animado (indeterminado) até chegar o primeiro progresso real.
        sb = self.statusBar()
        self.job_box = QWidget(); jb = QHBoxLayout(self.job_box); jb.setContentsMargins(0, 0, 4, 0); jb.setSpacing(8)
        self.job_label = QLabel(); self.job_label.setObjectName('Muted'); self.job_label.setMaximumWidth(320)
        self.progress = QProgressBar(); self.progress.setFixedSize(150, 8); self.progress.setTextVisible(False)
        self.job_pct = QLabel(); self.job_pct.setObjectName('Muted'); self.job_pct.setMinimumWidth(34)
        self.cancel_btn = QPushButton('Cancelar'); self.cancel_btn.setObjectName('Link'); self.cancel_btn.setFlat(True); self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.setToolTip('Interrompe a tarefa; nada é alterado'); self.cancel_btn.clicked.connect(self.cancel_jobs)
        for wdg in (self.job_label, self.progress, self.job_pct, self.cancel_btn):
            jb.addWidget(wdg)
        sb.addPermanentWidget(self.job_box); self.job_box.hide(); self.visible_jobs = []
        self.pages['corpus']['table'].clicked.connect(self.preview)
        self.timer = QTimer(self); self.timer.timeout.connect(self.autosave); self.timer.start(10000)
        self.theme.setCurrentText(theme_name(self.settings.value('theme', DEFAULT_THEME))); self.theme.currentTextChanged.connect(self.set_theme)
        self.set_theme(self.theme.currentText())
        self.go('home'); self.refresh()
        if check_recovery and self.recovery.exists():
            if QMessageBox.question(self, 'Recuperação', 'Existe um projeto recuperável da sessão anterior. Deseja abri-lo?',
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) == QMessageBox.Yes:
                self.safe(self.load_recovery)

    # ---------------------------------------------------------- estrutura
    def build_menu(self):
        m = self.menuBar(); f = m.addMenu('&Arquivo')
        for text, fn, key in [('Novo projeto', self.new, QKeySequence.New), ('Abrir projeto…', self.open_project, QKeySequence.Open),
                              ('Salvar', self.save, QKeySequence.Save), ('Salvar como…', self.save_as, QKeySequence.SaveAs),
                              (None, None, None), ('Importar material…', lambda: self.import_material(), None),
                              ('Importar resultado/gráfico externo…', lambda: (self.go('charts'), self.editor.import_external()), None),
                              (None, None, None), ('Relatório padrão do corpus (TXT)…', self.report, None), (None, None, None), ('Sair', self.close, QKeySequence.Quit)]:
            if text is None:
                f.addSeparator(); continue
            a = QAction(text, self); a.triggered.connect(fn)
            if key:
                a.setShortcut(key)
            f.addAction(a)
        t = m.addMenu('&Ferramentas')
        for text, fn in [('Fichas NotebookLM → variáveis…', lambda: FichasDialog(self).exec()), ('Converter fichas TXT/ZIP em XLSX…', lambda: convert_fichas(self)),
                         ('Numerar PDFs (001, 002…)…', lambda: enumerate_pdfs(self)), ('Lista de palavras vazias (stopwords)…', self.stopword_tool),
                         ('Idioma do corpus…', self.change_language), ('Abrir corpus de exemplo', self.example)]:
            a = QAction(text, self); a.triggered.connect(fn); t.addAction(a)
        h = m.addMenu('A&juda')
        a = QAction('Sobre o GraphoriText', self); a.triggered.connect(lambda: QMessageBox.about(self, 'GraphoriText', f'GraphoriText {VERSION} — um projeto Graphori\nAmbiente local de pesquisa textual.\n'
                                                                                              'Código sob GNU GPL v2 (ver LICENSE).\n'
                                                                                              'Manual: Ajuda → Manual do GraphoriText (PDF).\ngraphori.org'))
        h.addAction(a)
        m_pdf = QAction('Manual do GraphoriText (PDF)', self); m_pdf.triggered.connect(self.open_manual); h.addAction(m_pdf)

    def open_manual(self):
        """Abre o manual em PDF que acompanha o programa (pasta docs)."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        path = Path(__file__).resolve().parent / 'docs' / 'Manual_GraphoriText.pdf'
        if not path.exists():
            QMessageBox.information(self, 'Manual', 'O manual em PDF não foi encontrado na pasta docs do programa.'); return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def add_page(self, key, widget):
        self.stack.addWidget(widget); self.page_widgets[key] = widget

    def set_theme(self, name):
        QApplication.instance().setStyleSheet(stylesheet(name)) if QApplication.instance() else None
        self.settings.setValue('theme', name)
        c = colors(name); dark = c['mode'] == 'dark'
        for i in range(self.nav.topLevelItemCount()):
            self.nav.topLevelItem(i).setForeground(0, QColor(c['muted']))
        self.brand.setPixmap(brand_pixmap(30, dark))
        if hasattr(self, 'home'):
            self.home.set_dark(dark)

    def set_numbers_option(self, on):
        if bool(self.project.data.get('numbers')) == bool(on):
            return
        self.project.set_numbers(on); self.table_stamps.clear() if hasattr(self, 'table_stamps') else None
        self.changed(text=False); self.refresh()
        self.statusBar().showMessage('Números ' + ('agora contam como palavras' if on else 'voltaram a ser ignorados') +
                                     ' no vocabulário e nas próximas análises.', 8000)

    def show_pending(self):
        """Lista de pendências: o pesquisador marca o que já resolveu ou vai direto à etapa correspondente."""
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QCheckBox, QDialogButtonBox, QScrollArea, QWidget, QLabel
        p = self.project; items = p.pending_all(); done = p.data.get('pending_resolved') or {}
        d = QDialog(self); d.setWindowTitle('Itens para revisar'); lay = QVBoxLayout(d)
        info = QLabel('Marque <b>Resolvida</b> no que você já tratou: o item sai da contagem do botão amarelo e a decisão fica no Log '
                      'dos processos. Se a situação mudar, o item volta. Marcar como resolvida não libera etapas obrigatórias.')
        info.setWordWrap(True); lay.addWidget(info)
        area = QScrollArea(); area.setWidgetResizable(True); box = QWidget(); bl = QVBoxLayout(box); area.setWidget(box); lay.addWidget(area, 1)
        checks = []
        targets = [('Idioma', None), ('Importe', 'home'), ('Compostos', 'compounds'), ('Normalização', 'normalization'),
                   ('Erros', 'normalization'), ('Análises', 'results')]
        for item in items:
            row = QHBoxLayout(); bl.addLayout(row)
            c = QCheckBox('Resolvida'); c.setChecked(item in done); checks.append((item, c)); row.addWidget(c)
            lab = QLabel(item); lab.setWordWrap(True); row.addWidget(lab, 1)
            key = next((k for pre, k in targets if item.startswith(pre)), 'home')
            go = QPushButton('Ir para'); go.setToolTip('Abre a etapa onde isso se resolve')
            go.clicked.connect(lambda _=False, k=key, it=item: (d.accept(), self.change_language() if it.startswith('Idioma') else self.go(k)))
            row.addWidget(go)
        if not items:
            bl.addWidget(QLabel('Nenhuma pendência.'))
        bl.addStretch()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
        lay.addWidget(bb); fit_window(d, 760, 420)
        before = {it for it in items if it in done}
        if d.exec() != QDialog.Accepted:
            return
        changed = False
        for item, c in checks:
            if c.isChecked() != (item in before):
                p.set_pending_resolved(item, c.isChecked()); changed = True
        if changed:
            self.changed(text=False); self.refresh_status()

    def go(self, key):
        self.nav.setCurrentItem(self.nav_items[key])

    def page_key(self):
        it = self.nav.currentItem()
        return it.data(0, Qt.UserRole) if it else 'home'

    def nav_changed(self, item, _prev=None):
        key = item.data(0, Qt.UserRole) if item else None
        if not key:
            return
        self.stack.setCurrentWidget(self.page_widgets[key]); self.refresh_page(key); self.update_guide()

    def safe(self, fn):
        try:
            return fn()
        except Exception as e:
            QMessageBox.warning(self, 'GraphoriText', str(e)); return None

    # ------------------------------------------------------------ tabelas
    def make_table(self, key, editable=False):
        page = QWidget(); layout = QVBoxLayout(page)
        titles = {'corpus': ('Corpus', 'Uma linha por texto: ID textual estável, uma coluna Texto e uma coluna por variável. Duplo clique/F2 edita; '
                             'no Texto abre o editor integral. Ctrl+C/X/V, Delete, Ctrl+Z/Y e alça de preenchimento no canto da seleção.'),
                  'vocab': ('Vocabulário', 'Todas as palavras do corpus, com quantas vezes aparecem (Frequência) e em quantos textos (Textos).'),
                  'stats': ('Dados gerais', 'Contagens da base ativa e relatório padrão.'),
                  'logs': ('Log dos processos', 'Registro automático de cada operação (horário local; armazenado em UTC).'),
                  'decisions': ('Decisões metodológicas', 'Justificativas informadas pelo pesquisador e registros automáticos, com origem identificada.'),
                  'revisions': ('Revisões do corpus', 'Versões imutáveis: origem importada, preparação, normalização e entradas de análises. Exportáveis.')}
        layout.addWidget(heading(*titles[key]))
        tools = QHBoxLayout(); layout.addLayout(tools)
        search = QLineEdit(); search.setPlaceholderText('Pesquisar nesta tabela (IDs, variáveis e prévias)…'); search.setClearButtonEnabled(True); tools.addWidget(search, 1)
        scope = QComboBox(); scope.addItems(['Tabela completa', 'Linhas filtradas', 'Linhas selecionadas']); tools.addWidget(scope)
        b = QPushButton('Exportar CSV / XLSX / TXT'); b.clicked.connect(lambda: self.export(key)); tools.addWidget(b)
        if key == 'corpus':
            tools.addWidget(button('Importar planilha editada…', self.import_corpus_sheet,
                                   'Traz de volta o corpus exportado e editado fora do programa (XLSX, CSV ou TXT): '
                                   'textos e variáveis corrigidos, novas variáveis e novos textos. Você confere a prévia antes de aplicar.'))
            tools.addWidget(button('Ordem do arquivo', self.source_order))
            from PySide6.QtWidgets import QCheckBox
            self.numbers_box = QCheckBox('Considerar números (ex.: 22) como palavras')
            self.numbers_box.setToolTip('Ligado: números como 22, 2020 ou 3,5 entram no vocabulário e nas análises como qualquer palavra.\n'
                                        'Desligado (padrão): números são ignorados. Resultados já calculados não mudam.')
            self.numbers_box.toggled.connect(self.set_numbers_option); tools.addWidget(self.numbers_box)
        if key == 'stats':
            tools.addWidget(button('Relatório TXT', self.report))
        if key == 'decisions':
            tools.addWidget(primary('Registrar decisão', self.decision))
        if key == 'revisions':
            tools.addWidget(button('Exportar revisão selecionada', self.export_revision))
        table = SheetView(self, key); table.setAlternatingRowColors(True); table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        table.setSelectionBehavior(QAbstractItemView.SelectItems)
        table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed if key == 'corpus' else QAbstractItemView.NoEditTriggers)
        table.setWordWrap(False); table.verticalHeader().setDefaultSectionSize(28); table.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        # Medições de tamanho só sobre a área visível: evita milhares de chamadas
        # ao modelo Python (custosas quando há tarefa em segundo plano).
        table.verticalHeader().setResizeContentsPrecision(0); table.horizontalHeader().setResizeContentsPrecision(0)
        if key == 'corpus':
            table.horizontalHeader().sectionDoubleClicked.connect(self.rename_sheet_column)
            editbar = QHBoxLayout()
            for label, fn in [('Desfazer', self.undo_cells), ('Refazer', self.redo_cells), ('Nova linha', self.add_sheet_row), ('Nova variável', self.add_sheet_column)]:
                editbar.addWidget(button(label, fn))
            self.fill_mode = QComboBox(); self.fill_mode.addItem('Padrão automático', 'auto'); self.fill_mode.addItem('Copiar valores', 'copy'); self.fill_mode.addItem('Série (+1)', 'series')
            editbar.addWidget(QLabel('Arrastar canto:')); editbar.addWidget(self.fill_mode); editbar.addStretch(); layout.addLayout(editbar)
            split = QSplitter(Qt.Vertical); layout.addWidget(split, 1); split.addWidget(table)
            low = QWidget(); ll = QVBoxLayout(low); ll.setContentsMargins(0, 0, 0, 0)
            ll.addWidget(QLabel('Prévia • até 1.000 caracteres'))
            self.fulltext = QTextEdit(); self.fulltext.setReadOnly(True); ll.addWidget(self.fulltext)
            ll.addWidget(button('Abrir texto integral para leitura', self.read_full)); split.addWidget(low); split.setSizes([620, 160])
            main = split
        else:
            layout.addWidget(table, 1); main = table; split = None
        self.pages[key] = dict(table=table, search=search, scope=scope, columns=[], rows=[], model=None, proxy=None, tools=tools, main=main, split=split)
        debounce = QTimer(self); debounce.setSingleShot(True); debounce.setInterval(250); debounce.timeout.connect(lambda: self.filter(key))
        self.pages[key]['debounce'] = debounce; search.textChanged.connect(lambda: debounce.start())
        self.add_page(key, page)

    def fill(self, key, columns, rows):
        p = self.pages[key]; p.update(columns=columns, rows=rows)
        old_model = p['model']; old_proxy = p['proxy']
        model = TableModel(columns, rows, key, None, self, on_edit=self.apply_cells if key == 'corpus' else None)
        proxy = TableProxy(self); proxy.setSourceModel(model); p.update(model=model, proxy=proxy)
        t = p['table']; t.setSortingEnabled(False); t.setModel(proxy)
        t.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder); t.setSortingEnabled(True); proxy.sort(-1)
        for j, c in enumerate(columns):
            t.setColumnWidth(j, 560 if c == 'Texto' else 330 if c == 'Categoria' else 230 if c in ('Palavra', 'Detalhes', 'Justificativa', 'Rótulo') else 120)
        self.filter(key)
        if old_proxy:
            old_proxy.deleteLater()
        if old_model:
            old_model.deleteLater()

    def refresh(self):
        self.table_stamps.clear(); self.refresh_page('corpus')
        key = self.page_key()
        if key and key != 'corpus':
            self.refresh_page(key)
        self.refresh_status()

    def refresh_status(self):
        p = self.project
        base = 'Base ativa: ' + (p.active_base() if p.data['rows'] else '—'); self.base_badge.setToolTip(base)
        self.base_badge.setText(self.base_badge.fontMetrics().elidedText(base, Qt.ElideRight, 340))
        pend = p.pending_items() if p.data['rows'] else []
        self.pending_badge.setText(f'{len(pend)} item(ns) para revisar'); self.pending_badge.setVisible(bool(pend))
        self.pending_badge.setToolTip('Clique para ver a lista e marcar o que já foi resolvido:\n' + '\n'.join(pend))
        if hasattr(self, 'numbers_box'):
            self.numbers_box.blockSignals(True); self.numbers_box.setChecked(bool(p.data.get('numbers'))); self.numbers_box.blockSignals(False)
        name = Path(self.path).name if self.path else 'projeto não salvo'
        full = name + (' •' if self.dirty else ''); self.title.setToolTip(f'GraphoriText • {full}')
        self.title.setText(self.title.fontMetrics().elidedText(full, Qt.ElideRight, 320))
        self.setWindowTitle(f'GraphoriText {VERSION} • {name}' + (' • alterações pendentes' if self.dirty else ''))
        if self.page_key() == 'home':
            self.home.sync()
        self.update_guide()

    def install_space_controls(self):
        """Botão “Ampliar planilha” (e “Contexto”) em todas as telas com planilha; F11 alterna na tela atual."""
        from ui_common import SpaceControls
        self.space = {}

        def sc(key, host, keep, extra=(), ctx=None, splitters=()):
            self.space[key] = SpaceControls(key, self.page_widgets[key], host, keep, extra, ctx, splitters, self.guides.get(key))
        for key in ('corpus', 'vocab', 'stats', 'logs', 'decisions', 'revisions'):
            p = self.pages[key]
            sc(key, p['tools'], [p['main'], p['search']], splitters=[('previa', p['split'])] if p['split'] is not None else ())
        c = self.compounds
        sc('compounds', c.panel.bar, [c.split, c.prepare_btn], c.fb_widgets, c.ctx, [('lados', c.split)])
        n = self.normalization
        sc('normalization', n.panel.bar, [n.split, n.apply_btn], n.fb_widgets, n.ctx, [('lados', n.split)])
        sc('verify', self.verify.panel.bar, [self.verify.panel])
        sc('kwic', self.kwic.panel.bar, [self.kwic.panel, self.kwic.query])
        sc('results', self.results.list.bar, [self.results.split], splitters=[('lista', self.results.split)])
        sh = QShortcut(QKeySequence(Qt.Key_F11), self)
        sh.activated.connect(lambda: self.space[self.page_key()].toggle() if self.page_key() in self.space else None)

    def import_corpus_sheet(self):
        """Importa o corpus exportado e editado fora do programa: atualiza textos e variáveis pelo ID,
        acrescenta variáveis e textos novos; nada é excluído. Uma única operação, que pode ser desfeita."""
        import table_import as TI
        from page_preparo import offer_undo
        p = self.project
        if not self.edit_allowed() or not p.data['rows']:
            return
        path = TI.choose_file(self, 'Importar planilha do corpus editada')
        if not path:
            return
        got = TI.read_or_warn(self, path, [('ID', 'Código', 'Codigo', 'Id_texto')])
        if not got:
            return
        cols, rows = got; name = Path(path).name
        c_id = TI.find_col(cols, 'ID', 'Código', 'Codigo', 'Id_texto')
        pcols = p.data['columns']; prows = p.data['rows']; ignore = {'arquivo', 'extracao', 'uid'}
        colmap = {}; new_vars = []
        for c in cols:
            if c == c_id:
                continue
            pc = next((x for x in pcols if TI.norm_key(x) == TI.norm_key(c)), None)
            if pc:
                colmap[c] = pc
            elif TI.norm_key(c) not in ignore:
                new_vars.append(c)
        lookup = TI.id_index([str(r['ID']) for r in prows]); index = {str(r['ID']): i for i, r in enumerate(prows)}
        c_text = next((c for c, pc in colmap.items() if pc == 'Texto'), None)
        updates = {}; added = []; changes = []; problems = []; seen = set()
        clip = lambda s: (s[:90] + '…') if len(s) > 90 else s
        for i, r in enumerate(rows, 2):
            rid = r.get(c_id, '').strip()
            if not rid:
                if any(v.strip() for v in r.values()):
                    problems.append(dict(Linha=i, Item='—', Situação='Linha sem ID: não foi possível saber a que texto pertence.'))
                continue
            pid = lookup(rid)
            if pid is None:
                text = r.get(c_text, '').strip() if c_text else ''
                if not text:
                    problems.append(dict(Linha=i, Item=rid, Situação='ID não existe no corpus e a linha não tem texto: não foi acrescentada.')); continue
                if any(TI.same_id(rid, a['ID']) for a in added):
                    problems.append(dict(Linha=i, Item=rid, Situação='ID repetido na planilha: valeu a primeira linha.')); continue
                row = {c: '' for c in pcols}; row['ID'] = rid
                for fc, pc in colmap.items():
                    if pc != 'ID':
                        row[pc] = r.get(fc, '')
                for v in new_vars:
                    row[v] = r.get(v, '')
                added.append(row); changes.append(dict(Linha=i, Item=rid, Campo='Novo texto', Antes='—', Depois=clip(text))); continue
            if pid in seen:
                problems.append(dict(Linha=i, Item=pid, Situação='ID repetido na planilha: valeu a primeira linha.')); continue
            seen.add(pid); ri = index[pid]
            for fc, pc in colmap.items():
                if pc == 'ID':
                    continue
                new = r.get(fc, ''); old = str(prows[ri].get(pc, '') or '')
                if pc == 'Texto' and not new.strip() and old.strip():
                    problems.append(dict(Linha=i, Item=pid, Situação='Texto vazio na planilha: o texto atual foi mantido (nada é apagado por importação).')); continue
                if new.replace('\r\n', '\n').strip() != old.replace('\r\n', '\n').strip():
                    updates[ri, pc] = new; changes.append(dict(Linha=i, Item=pid, Campo=pc, Antes=clip(old) or '—', Depois=clip(new) or '—'))
            for v in new_vars:
                if r.get(v, '').strip():
                    updates[ri, v] = r[v]; changes.append(dict(Linha=i, Item=pid, Campo=f'{v} (nova variável)', Antes='—', Depois=clip(r[v])))
        missing = len(prows) - len(seen)
        intro = (f'Arquivo: <b>{name}</b>. A ligação é feita pelo ID (zeros à esquerda perdidos pelo Excel são reconhecidos). '
                 + (f'{missing} texto(s) do corpus não aparecem na planilha e continuam como estão — nada é excluído.' if missing > 0 else ''))
        if not TI.preview(self, 'Importar planilha do corpus', intro, changes, problems):
            return
        add_vars = [v for v in new_vars if any(k[1] == v for k in updates) or any(a.get(v) for a in added)]
        columns = pcols + add_vars
        new_rows = [dict(r, **{v: r.get(v, '') for v in add_vars}) for r in prows]
        for (ri, col), val in updates.items():
            new_rows[ri][col] = val
        for a in added:
            new_rows.append({c: a.get(c, '') for c in columns})
        text_changed = bool(added) or any(col == 'Texto' for _, col in updates)
        self.structure_change(columns, new_rows, f'Importar planilha do corpus ({name})', text=text_changed)
        p.ensure_uids(); p.log('Importar planilha do corpus', f'{name}: {len(changes)} alteração(ões); {len(added)} texto(s) novo(s); '
                                                              f'{len(add_vars)} variável(is) nova(s); {len(problems)} linha(s) não aplicada(s)')
        self.changed(text=text_changed); self.refresh()
        offer_undo(self, f'{len(changes)} alteração(ões) importada(s) de {name}.' + (' Os textos mudaram: reaplique os compostos e refaça a indicação de erros antes de analisar.' if text_changed else ''),
                   self.undo_cells)

    def update_guide(self):
        key = self.page_key(); bar = getattr(self, 'guides', {}).get(key)
        if bar is not None:
            bar.set(*guide_text(self, key))

    def refresh_page(self, key):
        p = self.project
        if key in ('home', 'compounds', 'normalization', 'verify', 'analysis', 'results', 'kwic'):
            {'home': self.home, 'compounds': self.compounds, 'normalization': self.normalization, 'verify': self.verify,
             'analysis': self.analysis_page, 'results': self.results, 'kwic': self.kwic}[key].sync(); return
        if key == 'charts':
            self.charts_page.sync(); return
        if key == 'corpus':
            stamp = (id(p), id(p.data['rows']), len(p.data['columns']))
            if self.table_stamps.get(key) != stamp:
                self.fill(key, p.data['columns'], p.data['rows']); self.fulltext.clear()
        elif key in ('vocab', 'stats'):
            if not p.has_lexical():
                self.fill(key, ['Palavra', 'Frequência', 'Textos', 'Categoria'] if key == 'vocab' else ['Indicador', 'Valor'], []); self.ensure_lexical(); return
            stamp = (id(p), id(p._lexical))
            if self.table_stamps.get(key) == stamp:
                return
            if key == 'vocab':
                self.fill(key, ['Palavra', 'Frequência', 'Textos', 'Categoria'], p.vocabulary())
            else:
                self.fill(key, ['Indicador', 'Valor'], p.stats())
        elif key == 'logs':
            stamp = (id(p), len(p.data['logs']))
            if self.table_stamps.get(key) == stamp:
                return
            self.fill(key, ['Data', 'Ação', 'Detalhes'], [dict(r, Data=local_time(r['Data'])) for r in p.data['logs']])
        elif key == 'decisions':
            stamp = (id(p), len(p.data['decisions']))
            if self.table_stamps.get(key) == stamp:
                return
            self.fill(key, ['Data', 'Decisão', 'Justificativa', 'Origem'], [dict(r, Data=local_time(r['Data']), Origem=r.get('Origem', 'Pesquisador')) for r in p.data['decisions']])
        elif key == 'revisions':
            stamp = (id(p), len(p.data['revisions']))
            if self.table_stamps.get(key) == stamp:
                return
            rows = [dict(Revisão=r['id'], Tipo=r['kind'], Rótulo=r['label'], Data=local_time(r['created']), Textos=len(r['rows']), Origem=r.get('parent') or '',
                         Usada_por=', '.join(a['id'] for a in p.data['analyses'] if a.get('revision') == r['id'])) for r in p.data['revisions'].values()]
            self.fill(key, ['Revisão', 'Tipo', 'Rótulo', 'Data', 'Textos', 'Origem', 'Usada_por'], rows)
        else:
            return
        self.table_stamps[key] = stamp

    # -------------------------------------------------------------- jobs
    def run_job(self, fn, done, label, failed=None, cancellable=False, quiet=False):
        return self.start_job(Job(fn, cancellable), done, label, failed, quiet)

    def show_job(self):
        """Mostra a tarefa visível mais recente; some quando não há nenhuma."""
        if not self.visible_jobs:
            self.job_box.hide(); return
        job, label = self.visible_jobs[-1]
        self.job_label.setText(self.job_label.fontMetrics().elidedText(label, Qt.ElideRight, 310)); self.job_label.setToolTip(label)
        v = getattr(job, 'last_progress', None)
        if v is None:
            self.progress.setRange(0, 0); self.job_pct.setText('')
        else:
            self.progress.setRange(0, 100); self.progress.setValue(v); self.job_pct.setText(f'{v}%')
        self.cancel_btn.setVisible(any(j.cancellable for j, _ in self.visible_jobs))
        self.job_box.show()

    def start_job(self, job, done, label, failed=None, quiet=False):
        self.jobs.add(job)
        if not quiet:  # tarefas silenciosas (ex.: recuperação automática) não acendem o indicador
            self.statusBar().clearMessage(); self.visible_jobs.append((job, label)); self.show_job()

        def on_progress(v):
            job.last_progress = v
            if self.visible_jobs and self.visible_jobs[-1][0] is job:
                self.show_job()

        def end():
            self.jobs.discard(job)
            self.visible_jobs = [(j, l) for j, l in self.visible_jobs if j is not job]; self.show_job()

        def finish(result):
            end(); done(result)

        def error(message):
            end()
            if failed:
                failed()
            if quiet:  # tarefa de fundo (ex.: recuperação automática): aviso discreto, sem janela repetida a cada 10 s
                self.statusBar().showMessage(f'{label}: não foi possível concluir ({message}). Tentará de novo.', 10000)
            else:
                QMessageBox.warning(self, 'GraphoriText', message)

        def cancelled():
            end()
            if failed:
                failed()
            self.statusBar().showMessage(f'{label} • cancelado; nenhum dado foi alterado')
        job.signals.done.connect(finish); job.signals.error.connect(error); job.signals.cancelled.connect(cancelled)
        job.signals.progress.connect(on_progress)
        self.pool.start(job)
        return job

    def run_engine(self, module, func, args, done, label, failed=None, kwargs=None, size=0, quiet=False):
        """Motor pesado: processo separado para entradas grandes (sem disputa de
        GIL com a interface); thread para entradas pequenas (sem custo de início)."""
        kwargs = kwargs or {}
        if size >= engines.PROCESS_THRESHOLD:
            job = ProcessJob(module, func, args, dict(kwargs, _numbers=bool(self.project.data.get('numbers'))))
        else:
            fn = engines.resolve(module, func); wants_cancel = engines.accepts(fn, 'cancel')
            job = Job(lambda progress, cancel: fn(*args, progress=progress, **(dict(kwargs, cancel=cancel) if wants_cancel else kwargs)), True)
        return self.start_job(job, done, label, failed, quiet)

    def cancel_jobs(self):
        for j in list(self.jobs):
            if j.cancellable:
                j.cancel()

    def ensure_lexical(self, callback=None):
        if self.project.has_lexical():
            if callback:
                callback()
            return
        if self.lex_running:
            if callback:
                self.lex_callbacks.append(callback)
            return
        self.lex_running = True; self.lex_callbacks = [callback] if callback else []
        project = self.project; rows = project.effective_rows(); key = project.lexical_key()

        def done(summary):
            self.lex_running = False; callbacks = self.lex_callbacks; self.lex_callbacks = []
            if self.project is project and project.lexical_key() == key:
                project.set_lexical(summary, key)
                k = self.page_key()
                if k in ('vocab', 'stats'):
                    self.refresh_page(k)
                self.statusBar().showMessage('Vocabulário calculado • reaproveitado até a próxima mudança de texto')
                for fn in callbacks:
                    fn()

        def failed():
            self.lex_running = False; self.lex_callbacks = []
        self.run_engine('core', 'lexical_summary', (rows,), done, 'Contando formas do corpus', failed, size=engines.text_size(rows))

    # ----------------------------------------------------------- corpus
    def source_order(self):
        p = self.pages['corpus']
        if p['proxy']:
            p['table'].horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder); p['proxy'].sort(-1)

    def filter(self, key):
        p = self.pages[key]
        if p['proxy']:
            p['proxy'].set_query(p['search'].text())

    def preview(self, *args):
        p = self.pages['corpus']; index = p['table'].currentIndex()
        if index.isValid() and p['proxy']:
            row = p['proxy'].mapToSource(index).row()
            if row < len(p['rows']):
                self.fulltext.setPlainText(preview(p['rows'][row].get('Texto', ''), 1000))

    def read_full(self):
        p = self.pages['corpus']; index = p['table'].currentIndex()
        if not index.isValid():
            return
        row = p['rows'][p['proxy'].mapToSource(index).row()]
        dialog = QDialog(self); dialog.setWindowTitle(f"Texto integral • ID {row['ID']}"); fit_window(dialog, 900, 650)
        layout = QVBoxLayout(dialog); text = QTextEdit(); text.setReadOnly(True); layout.addWidget(text)
        text.setPlainText(str(row.get('Texto', ''))); dialog.exec()

    def sync_history(self):
        if self.history_rows is not self.project.data['rows']:
            self.edit_history = []; self.edit_redo = []; self.history_rows = self.project.data['rows']

    def edit_allowed(self):
        if self.busy or self.lex_running:
            QMessageBox.information(self, 'Processamento', 'Aguarde a operação em andamento (ou cancele-a) antes de editar.'); return False
        return True

    def apply_cells(self, changes, label='Editar células', record=True):
        if not self.edit_allowed():
            return False
        self.sync_history(); rows = self.project.data['rows']; columns = self.project.data['columns']
        updates = {}
        for row, col, value in changes:
            if not 0 <= row < len(rows) or col not in columns:
                return False
            updates[row, col] = str(value)
        ids = [updates.get((i, 'ID'), str(r.get('ID', ''))) for i, r in enumerate(rows)]
        if any(not v.strip() for v in ids) or len(set(ids)) != len(ids):
            QMessageBox.warning(self, 'IDs do corpus', 'A operação deixaria IDs vazios ou duplicados. Nenhuma célula foi alterada.'); return False
        diff = [(row, col, str(rows[row].get(col, '')), val) for (row, col), val in updates.items() if str(rows[row].get(col, '')) != val]
        if not diff:
            return True
        for row, col, old, new in diff:
            rows[row][col] = new
        if record:
            self.edit_history.append(dict(type='cells', changes=diff, label=label)); self.edit_history = self.edit_history[-100:]; self.edit_redo.clear()
        p = self.pages['corpus']; model = p['model']
        if model and model.rows is rows:
            for row in {d[0] for d in diff}:
                model.update_search(row)
            lo = min(d[0] for d in diff); hi = max(d[0] for d in diff)
            model.dataChanged.emit(model.index(lo, 0), model.index(hi, len(columns) - 1), [Qt.DisplayRole, Qt.EditRole])
            p['proxy'].invalidate()
        text = any(col == 'Texto' for row, col, old, new in diff)
        if text:
            self.table_stamps.pop('vocab', None); self.table_stamps.pop('stats', None)
        self.project.log(label, f'{len(diff)} célula(s) alterada(s)' + ('; texto alterado: etapas dependentes marcadas como desatualizadas' if text else
                                                                      '; somente IDs/variáveis: preparação mantida') + '; resultados anteriores preservados')
        self.changed(text=text); self.preview(); return True

    def edit_text(self, index):
        if not self.edit_allowed():
            return
        p = self.pages['corpus']; src = p['proxy'].mapToSource(index); row = src.row()
        dialog = QDialog(self); dialog.setWindowTitle(f"Editar texto integral • ID {p['rows'][row]['ID']}"); fit_window(dialog, 950, 700)
        layout = QVBoxLayout(dialog); editor = QTextEdit(); editor.setAcceptRichText(False); editor.setPlainText(str(p['rows'][row].get('Texto', ''))); layout.addWidget(editor)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel); layout.addWidget(buttons); buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject)
        if dialog.exec() == QDialog.Accepted:
            self.apply_cells([(row, 'Texto', editor.toPlainText())], 'Editar texto integral')

    def undo_cells(self):
        if not self.edit_allowed():
            return
        self.sync_history()
        if not self.edit_history:
            return
        command = self.edit_history[-1]
        if command['type'] == 'cells':
            if not self.apply_cells([(r, c, old) for r, c, old, new in command['changes']], 'Desfazer: ' + command['label'], False):
                return
        else:
            self.restore_structure(command['before'], 'Desfazer: ' + command['label'])
        self.edit_history.pop(); self.edit_redo.append(command)

    def redo_cells(self):
        if not self.edit_allowed():
            return
        self.sync_history()
        if not self.edit_redo:
            return
        command = self.edit_redo[-1]
        if command['type'] == 'cells':
            if not self.apply_cells([(r, c, new) for r, c, old, new in command['changes']], 'Refazer: ' + command['label'], False):
                return
        else:
            self.restore_structure(command['after'], 'Refazer: ' + command['label'])
        self.edit_redo.pop(); self.edit_history.append(command)

    def restore_structure(self, state, label, text=True):
        self.project.data['columns'] = state['columns'][:]; self.project.data['rows'] = [dict(r) for r in state['rows']]
        self.project.ensure_uids(); self.history_rows = self.project.data['rows']
        self.project.log(label); self.changed(text=text); self.refresh()

    def structure_change(self, columns, rows, label, text=True):
        if not self.edit_allowed():
            return
        self.sync_history()
        before = dict(columns=self.project.data['columns'][:], rows=[dict(r) for r in self.project.data['rows']])
        after = dict(columns=columns[:], rows=[dict(r) for r in rows])
        self.restore_structure(after, label, text)
        self.edit_history.append(dict(type='structure', before=before, after=after, label=label)); self.edit_history = self.edit_history[-100:]; self.edit_redo.clear()

    def add_sheet_row(self):
        if not self.edit_allowed():
            return
        columns = self.project.data['columns']; rows = self.project.data['rows']; ids = {r['ID'] for r in rows}; i = 1
        while str(i).zfill(3) in ids:
            i += 1
        row = {c: '' for c in columns}; row['ID'] = str(i).zfill(3)
        self.structure_change(columns, rows + [row], 'Adicionar linha')

    def add_sheet_column(self):
        if not self.edit_allowed():
            return
        name, ok = QInputDialog.getText(self, 'Nova variável', 'Nome da coluna:'); name = name.strip()
        if not ok or not name:
            return
        if name.casefold() in {c.casefold() for c in self.project.data['columns']} or name == UID:
            QMessageBox.warning(self, 'Variável', 'Já existe uma coluna com esse nome.'); return
        self.structure_change(self.project.data['columns'] + [name], [dict(r, **{name: ''}) for r in self.project.data['rows']], 'Adicionar variável', text=False)

    def delete_sheet_rows(self):
        if not self.edit_allowed():
            return
        p = self.pages['corpus']; proxy = p['proxy']
        chosen = {proxy.mapToSource(i).row() for i in p['table'].selectedIndexes()}
        if not chosen:
            return
        self.structure_change(self.project.data['columns'], [r for i, r in enumerate(self.project.data['rows']) if i not in chosen], 'Excluir linhas selecionadas')

    def delete_sheet_column(self):
        if not self.edit_allowed():
            return
        p = self.pages['corpus']; index = p['table'].currentIndex()
        if not index.isValid():
            return
        name = p['columns'][index.column()]
        if name in ('ID', 'Texto'):
            QMessageBox.information(self, 'Colunas', 'ID e Texto são colunas obrigatórias.'); return
        self.structure_change([c for c in p['columns'] if c != name], [{c: v for c, v in r.items() if c != name} for r in p['rows']], 'Excluir variável', text=False)

    def rename_sheet_column(self, column):
        if not self.edit_allowed():
            return
        p = self.pages['corpus']; old = p['columns'][column]
        if old in ('ID', 'Texto'):
            return
        name, ok = QInputDialog.getText(self, 'Renomear variável', 'Nome:', text=old); name = name.strip()
        if not ok or not name or name == old:
            return
        if name.casefold() in {c.casefold() for c in p['columns']}:
            QMessageBox.warning(self, 'Variável', 'Já existe uma coluna com esse nome.'); return
        self.structure_change([name if c == old else c for c in p['columns']], [{name if c == old else c: v for c, v in r.items()} for r in p['rows']], 'Renomear variável', text=False)

    # ------------------------------------------------------- projeto
    def changed(self, text=True):
        self.project.touch(text)
        if text:
            self.table_stamps.pop('vocab', None); self.table_stamps.pop('stats', None)
        self.table_stamps.pop('logs', None); self.table_stamps.pop('revisions', None)
        self.revision += 1; self.dirty = True
        self.statusBar().showMessage('Alterações pendentes • recuperação automática a cada 10 segundos'); self.refresh_status()

    def autosave(self):
        if not self.dirty or self.auto_running or self.auto_revision == self.revision or self.busy:
            return
        project = self.project; revision = self.revision; data = project.to_disk(); self.auto_running = True

        def done(_):
            self.auto_running = False
            if self.project is project:
                self.auto_revision = revision

        def failed():
            self.auto_running = False
        self.run_job(lambda progress: atomic_json(self.recovery, data), done, 'Salvando recuperação em segundo plano', failed, quiet=True)

    def guard(self):
        if self.busy or self.auto_running or self.lex_running:
            QMessageBox.information(self, 'Processamento', 'Aguarde a operação em andamento antes de substituir ou fechar o projeto.'); return False
        if not self.dirty:
            return True
        answer = QMessageBox.question(self, 'Salvar alterações', 'Salvar as alterações antes de continuar?', QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if answer == QMessageBox.Cancel:
            return False
        if answer == QMessageBox.Save:
            return self.save()
        return True

    def set_project(self, project, path=None, dirty=False):
        self.project = project; self.path = path; self.dirty = dirty; self.history_rows = None; self.edit_history = []; self.edit_redo = []
        from core import TOKEN_RE
        TOKEN_RE.set_numbers(project.data.get('numbers', False))
        self.editor.clear()
        if project.data['charts']:
            self.editor.load(project.data['charts'][-1])
        self.refresh()

    def new(self):
        if not self.guard():
            return
        self.set_project(Project()); self.recovery.unlink(missing_ok=True); self.go('home')

    def save_as(self):
        old = self.path; self.path = None
        if not self.save():
            self.path = old

    def save(self):
        if self.busy or self.auto_running:
            QMessageBox.information(self, 'Processamento', 'Aguarde a operação em andamento antes de salvar o projeto.'); return False
        path = self.path
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, 'Salvar projeto', 'projeto.graphoritext', 'Projeto GraphoriText (*.graphoritext)')
        if not path:
            return False

        def action():
            self.project.save(path); self.path = path; self.dirty = False; self.recovery.unlink(missing_ok=True)
            self.statusBar().showMessage('Projeto salvo.'); self.refresh_status(); return True
        return bool(self.safe(action))

    def load_recovery(self):
        self.set_project(Project.load(self.recovery), None, True); self.changed(text=False)

    def open_project(self, path=None):
        if not self.guard():
            return
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, 'Abrir projeto', '', 'Projetos GraphoriText (*.graphoritext);;Todos os arquivos (*)')
        if not path:
            return

        def done(p):
            self.busy = False; self.set_project(p, path)
            if p.data.get('migrations'):
                last = p.data['migrations'][-1]
                if last.get('De') == 'esquema 1':
                    self.dirty = True
                    QMessageBox.information(self, 'Projeto migrado', 'Projeto de versão anterior convertido para o esquema 2: '
                                            'dados, decisões e resultados preservados. Salve para gravar no novo formato.')
            self.go('home')
        self.busy = True
        self.run_job(lambda progress: Project.load(path), done, 'Abrindo projeto', lambda: setattr(self, 'busy', False))

    def import_material(self, mode='documentos', paths=None):
        if self.busy or self.lex_running:
            return
        wiz = ImportWizard(self, mode)
        if paths:
            wiz.set_paths(paths)
        if wiz.exec() != QDialog.Accepted:
            return
        if wiz.mode() == 'resultado':
            self.go('charts'); self.editor.import_external(wiz.paths[0]); return
        self.apply_interpretation(wiz.interp, append=wiz.append.currentIndex() == 1, declared=wiz.declare.isChecked(),
                                  intent=wiz.intent.currentText(), files=', '.join(Path(p).name for p in wiz.paths),
                                  language=wiz.language.currentData())

    def apply_interpretation(self, it, append=False, declared=False, intent='', files='', language=''):
        p = self.project
        if append and p.data['rows']:
            cols = list(p.data['columns'])
            for c in it.columns:
                if c not in cols:
                    cols.append(c)
            rows = p.data['rows'] + [dict(r) for r in it.rows]
            for r in rows:
                for c in cols:
                    r.setdefault(c, '')
            self.structure_change(cols, rows, f'Acrescentar material: {files}')
            p.log('Acrescentar material', f'{len(it.rows)} textos de {files}; {it.description}')
        else:
            if p.data['rows'] and QMessageBox.question(self, 'Substituir corpus', 'Substituir o corpus atual? As análises e revisões anteriores continuarão preservadas no projeto.',
                                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
            p.data.update(columns=list(it.columns), rows=[dict(r) for r in it.rows], selected={})
            p.ensure_uids(); p.set_source(files)
            p.data['material'] = dict(kind=it.kind, intent=intent, declared_prepared=False, notes=it.description)
            p.log('Importar material', f'{files}: {it.description} IDs e ordem preservados; revisão de origem {p.data["source"]["revision"]}')
            self.history_rows = None; self.changed(text=True)
            self.pages['corpus']['search'].clear(); self.refresh()
        if language:
            self.set_language(language)
        if declared:
            self.compounds.declare_prepared(ask=False)
        self.go('corpus'); self.statusBar().showMessage(f'{len(it.rows)} textos importados • IDs originais preservados')

    def import_data(self):
        """Importação direta de tabela/IRaMuTeQ (compatível com a 0.4)."""
        if self.busy or self.lex_running:
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Importar corpus', '', 'Corpus (*.csv *.xlsx *.txt *.tsv)')
        if not path:
            return
        if self.project.data['rows'] and QMessageBox.question(self, 'Substituir corpus', 'Substituir o corpus atual? As análises anteriores continuarão preservadas.',
                                                              QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.busy = True

        def done(result):
            self.busy = False; columns, rows = result
            self.project.data.update(columns=columns, rows=rows, selected={}); self.project.ensure_uids(); self.project.set_source(Path(path).name)
            self.project.log('Importar corpus', f'{Path(path).name}: {len(rows)} textos; IDs e ordem do arquivo preservados')
            self.history_rows = None; self.changed(); self.pages['corpus']['search'].clear(); self.go('corpus'); self.refresh()
            self.statusBar().showMessage(f'{len(rows)} textos importados • prévias de até 180 caracteres • IDs originais preservados')
        self.run_job(lambda progress: import_corpus(path), done, 'Importando corpus em segundo plano', lambda: setattr(self, 'busy', False))

    def example(self):
        if not self.guard():
            return
        p = Project(); p.data['columns'] = ['ID', 'Texto', 'Grupo', 'Ano']
        p.data['rows'] = [{'ID': str(i + 1).zfill(3), 'Texto': text, 'Grupo': group, 'Ano': '2026'} for i, (text, group) in enumerate([
            ('O trabalho e a saúde fazem parte da vida. O retorno ao trabalho requer apoio.', 'A'),
            ('O apoio da família ajuda no cuidado e no trabalho.', 'B'),
            ('A saúde e o cuidado exigem políticas públicas e apoio.', 'A')])]
        p.ensure_uids(); p.set_source('corpus fictício de exemplo'); p.data['language'] = 'pt'; p.log('Abrir corpus fictício')
        self.set_project(p, None, True); self.changed(); self.go('corpus')

    # ------------------------------------------------------------ idioma
    def set_language(self, code):
        from stopwords import language_label, ensure_list
        p = self.project
        if p.data.get('language') == code:
            return
        old = p.data.get('language')
        p.data['language'] = code; ensure_list(p)
        p.log('Definir idioma do corpus', f'{language_label(old)} → {language_label(code)}')
        p.decide('Idioma do corpus', f'{language_label(code)} (informado pelo pesquisador).', 'Registro automático')
        if old and p.errors_indicated():  # as regras de erros/variantes dependem do idioma: refazer a indicação
            p.data['normalization']['scan_fp'] = None
        self.changed(text=False)

    def ensure_language(self):
        """Pergunta o idioma se ainda não foi informado. Retorna False se o usuário cancelar."""
        if self.project.data.get('language'):
            return True
        return self.change_language()

    def change_language(self):
        from stopwords import LANGUAGES
        labels = list(LANGUAGES.values()); cur = LANGUAGES.get(self.project.data.get('language') or '', labels[0])
        choice, ok = QInputDialog.getItem(self, 'Idioma do corpus', 'Informe o idioma do corpus.\n'
                                          'Ele ajusta a lista de palavras vazias (stopwords) e as regras de detecção de erros e variantes.',
                                          labels, labels.index(cur), False)
        if not ok:
            return False
        self.set_language(next(k for k, v in LANGUAGES.items() if v == choice))
        return True

    def stopword_tool(self):
        from ui_common import StopwordDialog
        StopwordDialog(self).exec()

    # ------------------------------------------------------------ análise
    def analyze(self, method='frequências', reuse=False):
        if self.busy:
            return
        if not self.project.data['rows']:
            QMessageBox.information(self, 'Análise', 'Importe um corpus primeiro.'); return
        if not self.ensure_language():
            return
        blockers = self.project.analysis_blockers()
        if blockers:
            QMessageBox.information(self, 'Antes da análise', 'Para manter a ordem do método (compostos → erros de redação → stopwords → análise), falta:\n\n'
                                    + '\n'.join(f'{i}. {b}' for i, b in enumerate(blockers, 1)))
            self.go('compounds' if self.project.preparation_state()[0] != 'válida' else 'normalization'); return
        if not self.project.has_lexical():
            self.ensure_lexical(lambda: self.analyze(method, reuse)); return
        if method == 'estatisticas':
            self.execute_analysis(dict(method='estatisticas', selected={}, minimum=1)); return
        if method == 'especificidades' and not self.project.variables():
            QMessageBox.information(self, 'Especificidades', 'O corpus não tem variáveis (colunas além de ID e Texto). Especificidades e AFC '
                                    'comparam as modalidades de uma variável — por exemplo, "tipo" ou "ano".'); return
        previous = self.project.data['analysis_configs'].get(method) if reuse else None
        dialog = TermSelectionDialog(self, method, previous)
        if dialog.exec() == QDialog.Accepted:
            self.execute_analysis(dialog.configuration())

    def execute_analysis(self, configuration):
        p = self.project
        if not p.ready_for_analysis():
            raise ValueError('Preparação do corpus pendente.')
        configuration = copy.deepcopy(configuration); method = configuration.setdefault('method', 'frequências')
        eff = p.effective_rows()
        if method in ('frequências', 'nuvem'):
            rows = A.frequencies(p.vocabulary(), configuration['selected'], configuration['minimum'])
            if method == 'nuvem':
                rows = rows[:configuration['top']]
            if not rows:
                QMessageBox.information(self, 'Análise', 'Selecione ao menos uma palavra que satisfaça o mínimo de frequência.'); return
            return self.finish_analysis(configuration, eff, dict(rows=rows))
        if method == 'estatisticas':
            rows_in = [dict(ID=r.get('ID'), Texto=r.get('Texto', '')) for r in eff]; self.busy = True

            def done_stats(res):
                self.busy = False; self.finish_analysis(configuration, eff, dict(result=res))
            self.run_engine('lexical', 'text_stats', (rows_in,), done_stats, 'Calculando estatísticas textuais', lambda: setattr(self, 'busy', False),
                            size=engines.text_size(rows_in)); return
        if method == 'nucleo':
            vocab = {r['Palavra']: r['Frequência'] for r in p.vocabulary()}
            core = configuration.get('core') or []
            missing = [w for w in core if w not in vocab]
            if not core or missing:
                QMessageBox.information(self, 'Núcleo de associação', 'Escreva no campo Núcleo ao menos uma palavra que exista no corpus.' +
                                        (f"\nNão encontradas: {', '.join(missing)}" if missing else '')); return
            terms = [w for w, s in configuration['selected'].items() if s and vocab.get(w, 0) >= configuration['minimum'] and w not in core]
            if not terms:
                QMessageBox.information(self, 'Núcleo de associação', 'Marque palavras candidatas (além das do núcleo).'); return
            rows_in = [dict(ID=r.get('ID'), Texto=r.get('Texto', '')) for r in eff]; self.busy = True

            def done_core(res):
                self.busy = False; self.finish_analysis(configuration, eff, dict(result=res))
            self.run_engine('lexical', 'core_association', (rows_in, core, terms), done_core, 'Calculando o núcleo de associação',
                            lambda: setattr(self, 'busy', False), kwargs=dict(size=configuration['size'], min_cooc=configuration['min_cooc']),
                            size=engines.text_size(rows_in)); return
        if method in ('chd', 'especificidades'):
            vocab = {r['Palavra']: r['Frequência'] for r in p.vocabulary()}
            terms = [w for w, s in configuration['selected'].items() if s and vocab.get(w, 0) >= configuration['minimum']]
            if len(terms) < 3:
                QMessageBox.information(self, 'Análise', 'Selecione ao menos três palavras que satisfaçam o mínimo de frequência.'); return
            self.busy = True

            def done_lex(res):
                self.busy = False; self.finish_analysis(configuration, eff, dict(result=res))

            def failed():
                self.busy = False
            if method == 'chd':
                rows_in = [dict(ID=r.get('ID'), Texto=r.get('Texto', '')) for r in eff]
                self.run_engine('lexical', 'chd', (rows_in, terms), done_lex, 'Calculando a CHD (método de Reinert)', failed,
                                kwargs=dict(size=configuration['size'], classes=configuration['classes'], min_freq=configuration['minimum'],
                                            max_forms=configuration['max_forms'], min_class=configuration['min_class']), size=engines.text_size(rows_in))
            else:
                var = configuration['variable']
                rows_in = [dict(ID=r.get('ID'), Texto=r.get('Texto', ''), **{var: r.get(var, '')}) for r in eff]
                self.run_engine('lexical', 'specificities', (rows_in, terms, var), done_lex, 'Calculando especificidades e AFC', failed,
                                kwargs=dict(min_freq=configuration['minimum'], max_forms=configuration['max_forms']), size=engines.text_size(rows_in))
            return
        vocab = {r['Palavra']: r['Frequência'] for r in p.vocabulary()}
        terms = [w for w, s in configuration['selected'].items() if s and vocab.get(w, 0) >= configuration['minimum']]
        if len(terms) < 2:
            QMessageBox.information(self, 'Similitude', 'Selecione ao menos dois termos que satisfaçam o mínimo de frequência.'); return
        self.busy = True
        rows_in = [dict(ID=r.get('ID'), Texto=r.get('Texto', '')) for r in eff]

        def done(res):
            self.busy = False; self.finish_analysis(configuration, eff, dict(result=res))
        self.run_engine('analysis', 'similitude_with_layout', (rows_in, terms), done, 'Calculando similitude', lambda: setattr(self, 'busy', False),
                        kwargs=dict(size=configuration['size'], index=configuration['index'], graph=configuration['graph'],
                                    threshold=configuration['threshold'], max_terms=configuration['max_terms']), size=engines.text_size(rows_in))

    def finish_analysis(self, configuration, eff, payload):
        p = self.project; method = configuration['method']
        prep = p.data['preparation']; norm = p.data['normalization'].get('applied') if p.normalization_state()[0] == 'válida' else None
        parent = norm['revision'] if norm else prep['revision']
        rid = p.add_revision('entrada de análise', f"Entrada de {METHODS[method]['title']}", eff, parent=parent)
        aid = f"A{len(p.data['analyses']) + 1:03d}"
        selected = {k: True for k, v in configuration['selected'].items() if v}
        analysis = dict(id=aid, method_key=method, method=METHODS[method]['title'] + ('; sem lematização' if method == 'frequências' else ''),
                        created=now(), revision=rid, text_fingerprint=p.text_fingerprint(eff), base=p.active_base(), configuration=configuration,
                        selected=selected, preparation=dict(terms=prep['terms'][:], revision=prep['revision'], created=prep['created']),
                        normalization=dict(revision=norm['revision'], rules=len(norm['rules'])) if norm else None,
                        language=p.data.get('language'), stopwords=dict(source=(p.data.get('stopwords') or {}).get('source'),
                                                                        size=len((p.data.get('stopwords') or {}).get('words', [])),
                                                                        removed=configuration.get('stopwords_removed')))
        if method in ('frequências', 'nuvem'):
            analysis['rows'] = payload['rows']; analysis['parameters'] = dict(minimum=configuration['minimum'], top=configuration['top'])
        elif method == 'similitude':
            res = payload['result']; layout = res.pop('layout')
            analysis['result'] = res; analysis['parameters'] = res['parameters']; analysis['layout'] = {k: list(v) for k, v in layout.items()}
        else:
            analysis['result'] = payload['result']; analysis['parameters'] = payload['result'].get('parameters', {})
        p.data['analyses'].append(analysis)
        p.data['analysis_configs'][method] = copy.deepcopy(configuration)
        import chart_styles as CS
        from style_dialog import default_style
        kinds = METHODS[method].get('charts', [method]); names = []
        for kind in kinds:
            style = default_style(kind); elements = CS.build(kind, analysis, style['params'])
            suffix = '' if len(kinds) == 1 else f" — {dict(dendrograma='dendrograma', afc='AFC').get(kind, kind)}"
            base = METHODS[method]['title'].split(' — ')[0] if len(kinds) > 1 else METHODS[method]['title']
            chart = dict(name=f"{aid} • {base}{suffix}", analysis=aid, method=method, kind=kind, revision=rid,
                         source='análise GraphoriText', original=G.clone(elements), edited=G.clone(elements), manual_edit=False, created=now(), style=style)
            p.data['charts'].append(chart); names.append(chart['name'])
        analysis['chart'] = names[0]; analysis['charts'] = names
        chart = next(c for c in p.data['charts'] if c['name'] == names[0])
        p.log('Executar análise', f"{aid} {analysis['method']}; revisão {rid}; {len(selected)} termos selecionados; parâmetros {json.dumps(analysis['parameters'], ensure_ascii=False)}")
        self.changed(text=False); self.editor.load(chart); self.go('charts')
        # compatibilidade: a 0.4 guardava cópia do corpus em cada análise; agora há a revisão compartilhada.
        return analysis

    def result_tables(self, an):
        key = an.get('method_key', 'frequências')
        if key in ('frequências', 'nuvem') or 'rows' in an:
            return [('Resultado', ['Palavra', 'Frequência', 'Textos'], an.get('rows', []))]
        r = an['result']
        if key == 'estatisticas':
            return [('Resumo', ['Medida', 'Valor'], r['summary']), ('Formas mais frequentes', ['Posição', 'Forma', 'Frequência'], r['top']),
                    ('Zipf (pontos do gráfico)', ['Posição', 'Frequência'], [dict(Posição=a, Frequência=b) for a, b in r['zipf']])]
        if key == 'chd':
            st = r['stats']
            resumo = [dict(Medida=m, Valor=v) for m, v in [('Segmentos de texto', st['segmentos']), ('Segmentos com formas ativas', st['segmentos_ativos']),
                      ('Segmentos classificados', st['classificados']), ('Percentual classificado', st['percentual_classificado']),
                      ('Formas ativas', st['formas_ativas']), ('Classes', len(r['classes'])), ('Tamanho mínimo da classe (segmentos)', st['tamanho_minimo'])]]
            afc = (r.get('afc') or {}).get('points', [])
            return [('Classes', ['Classe', 'ST', 'Percentual'], r['classes']), ('Resumo da classificação', ['Medida', 'Valor'], resumo),
                    ('Perfis (χ²)', ['Classe', 'Forma', 'Chi2', 'p', 'ST_na_classe', 'ST_total', 'Percentual'], r['profiles']),
                    ('Segmentos típicos', ['Classe', 'Ordem', 'Pontuação', 'Segmento', 'Texto'], r['typical']),
                    ('AFC (coordenadas)', ['Elemento', 'Tipo', 'Classe', 'Chi2', 'p', 'F1', 'F2', 'F3'] + AFC_QUALITY, afc),
                    ('Segmentos por classe', ['Segmento', 'Classe'], r['assignment'])]
        if key == 'nucleo':
            st = r['stats']
            resumo = [dict(Medida=m, Valor=v) for m, v in [('Núcleo', ', '.join(r['core'])), ('Segmentos de texto', st['segmentos']),
                      ('Segmentos com o núcleo', st['segmentos_com_nucleo']), ('Percentual com o núcleo', st['percentual']),
                      ('Palavras candidatas', st['formas_candidatas']), ('Palavras testadas (coocorrência mínima atingida)', st['formas_testadas'])]]
            return [('Associações ao núcleo', ['Forma', 'Com_o_núcleo', 'Segmentos_com_a_forma', 'Esperado', 'Razão', 'Percentual_da_forma',
                                                'Percentual_do_núcleo', 'G2', 'p_G2', 'p_G2_Bonferroni', 'Chi2', 'p', 'p_Bonferroni', 'MI', 'DeltaP',
                                                'Jaccard', 'Situação'], r['associations']),
                    ('Composição do núcleo', ['Palavra', 'Segmentos', 'Percentual_do_núcleo'], r['composition']),
                    ('Resumo do núcleo', ['Medida', 'Valor'], resumo)]
        if key == 'especificidades':
            afc = (r.get('afc') or {}).get('points', [])
            return [('Modalidades', ['Modalidade', 'Textos', 'Ocorrências', 'Formas_selecionadas'], r['modalities']),
                    ('Listas por modalidade (p)', ['Modalidade', 'Forma', 'Na_modalidade', 'Total', 'Esperado', 'Percentual', 'Especificidade', 'p',
                                                   'Situação'], r.get('by_modality') or [dict(Modalidade='Recalcule a análise para gerar estas listas (versão 0.9 ou mais nova).')]),
                    ('Grupos de palavras (p)', GROUP_COLUMNS, r.get('groups') or [dict(Grupo='Nenhum grupo ainda: use “Grupo de palavras × modalidades…” '
                                                                                          'acima (com esta execução selecionada).')]),
                    ('Especificidades (todas)', ['Forma', 'Frequência'] + r['mods'], r['specificities']),
                    ('AFC (coordenadas)', ['Elemento', 'Tipo', 'Modalidade', 'Especificidade', 'p', 'Frequência', 'F1', 'F2', 'F3'] + AFC_QUALITY, afc)]
        return [('Nós', ['Termo', 'Segmentos'], r['nodes']), ('Arestas', ['Termo_A', 'Termo_B', 'Coocorrência', 'Índice', 'Grafo'], r['edges']),
                ('Segmentos', ['Segmento', 'ID', 'Ordem', 'Palavras'], r['segment_table'])]

    # -------------------------------------------------------- exportações
    def export(self, key):
        p = self.pages[key]; proxy = p['proxy']; model = p['model']
        if not model:
            return
        scope = p['scope'].currentIndex()
        if scope == 0:
            rows = model.rows
        elif scope == 1:
            rows = [model.rows[proxy.mapToSource(proxy.index(i, 0)).row()] for i in range(proxy.rowCount())]
        else:
            selected = sorted({index.row() for index in p['table'].selectedIndexes()})
            rows = [model.rows[proxy.mapToSource(proxy.index(row, 0)).row()] for row in selected]
        if not rows:
            QMessageBox.information(self, 'Exportar', 'Nada a exportar: a tabela (ou a seleção/filtro escolhido) está vazia.'); return
        export_rows(self, p['columns'][:], rows, key, about=self.table_about(key, p['scope'].currentText(), p['search'].text()))

    def table_about(self, key, scope, query=''):
        """Explicação gravada junto com a tabela exportada (aba Leia-me e confirmação)."""
        from core import now
        p = self.project; n = len(p.data['rows'])
        prepared = p.ready_for_analysis()
        base = p.active_base() + ('' if prepared else ': expressões como "saúde da família" aparecem como palavras separadas')
        about = {
            'vocab': [('O que é', 'Vocabulário do corpus: cada linha é uma palavra (forma) diferente encontrada nos textos.'),
                      ('Palavra', 'A forma em minúsculas, como aparece no texto (sem lematização: "casa" e "casas" são linhas diferentes).'),
                      ('Frequência', 'Quantas vezes a palavra aparece em todo o corpus.'),
                      ('Textos', f'Em quantos textos ela aparece (de {n}).'),
                      ('Categoria', 'Tipo da palavra: de conteúdo, funcional (artigo, preposição, pronome, conjunção) ou termo composto. '
                                    'É só uma indicação; nada é excluído por causa dela.'),
                      ('Base usada', base),
                      ('Para que serve', 'Consulta diagnóstica. A escolha dos termos de uma análise é feita em "Escolher análise".')],
            'corpus': [('O que é', 'Base de textos: uma linha por texto, coluna ID, coluna Texto (integral) e uma coluna por variável.'),
                       ('Texto', 'Conteúdo completo, sem cortes (a tela mostra só uma prévia).')],
            'stats': [('O que é', 'Contagens gerais do corpus.'), ('Base usada', base)],
            'logs': [('O que é', 'Registro automático de cada operação feita no projeto.')],
            'decisions': [('O que é', 'Decisões metodológicas: justificativas do pesquisador e registros automáticos (coluna Origem).')],
            'revisions': [('O que é', 'Versões guardadas do corpus (origem, preparação, normalização, entradas de análises).')],
            'listas_por_modalidade_(p)': [
                ('O que é', 'Para cada modalidade da variável, as palavras que aparecem mais (ou menos) do que o esperado nela.'),
                ('Na_modalidade / Total', 'Ocorrências da palavra na modalidade e no corpus inteiro.'),
                ('Esperado', 'Quantas vezes a palavra apareceria na modalidade se estivesse distribuída por igual.'),
                ('Especificidade', 'Índice de Lafon (lei hipergeométrica): +log10(p) quando a palavra é sobrerrepresentada, −log10(p) quando é sub-representada.'),
                ('p', 'Probabilidade de a diferença ocorrer por acaso. Só entram na lista associações com p ≤ 0,05 (|especificidade| ≥ 1,30).')],
            'associações_ao_núcleo': [
                ('O que é', 'Órbita lexical: palavras que aparecem junto do núcleo (a palavra ou o grupo escolhido) nos segmentos de texto. '
                            'Um segmento tem o núcleo quando contém qualquer palavra do grupo. Análise própria do GraphoriText.'),
                ('G2, p_G2, p_G2_Bonferroni', 'Log-verossimilhança (Dunning, 1993), a medida principal: confiável também para palavras pouco '
                                              'frequentes. Significância: p_G2_Bonferroni ≤ 0,05.'),
                ('MI', 'Informação mútua (Church e Hanks, 1990): log2 do observado/esperado; destaca combinações raras e exclusivas.'),
                ('DeltaP', 'Medida direcional (usada em redes de colocação): quanto a presença do núcleo aumenta a chance de a palavra aparecer.'),
                ('Com_o_núcleo / Segmentos_com_a_forma', 'Segmentos com a palavra e o núcleo juntos / segmentos com a palavra.'),
                ('Esperado / Razão', 'Segmentos juntos esperados se não houvesse relação, e quantas vezes o observado supera o esperado.'),
                ('Percentual_da_forma / Percentual_do_núcleo', 'Quanto da palavra aparece com o núcleo, e quanto do núcleo aparece com a palavra.'),
                ('Jaccard', 'Sobreposição entre os segmentos da palavra e os do núcleo (0 a 1).'),
                ('Chi2, p', 'χ² de uma tabela 2 × 2 de segmentos (1 grau de liberdade), positivo = atração, negativo = repulsão; p desse teste.'),
                ('p_Bonferroni', 'p corrigido pelo número de palavras testadas (muitas comparações): use este para afirmar significância.')],
            'grupos_de_palavras_(p)': [
                ('O que é', 'Cada grupo de palavras escolhido pelo pesquisador, somado como se fosse uma forma só, em cada modalidade da variável.'),
                ('Na_modalidade / Total', 'Ocorrências das palavras do grupo na modalidade e no corpus inteiro.'),
                ('Esperado', 'Quantas ocorrências o grupo teria na modalidade se estivesse distribuído por igual.'),
                ('Especificidade', 'Índice de Lafon (lei hipergeométrica): +log10(p) se o grupo aparece mais que o esperado, −log10(p) se menos.'),
                ('p, Situação', 'Probabilidade de a diferença ser acaso; sobrerrepresentado/sub-representado quando p ≤ 0,05.')],
            'afc_(coordenadas)': [
                ('O que é', 'Coordenadas da Análise Fatorial de Correspondência usadas no gráfico.'),
                ('F1, F2, F3', 'Posição do elemento em cada fator.'),
                ('p', 'Significância da associação da palavra com a classe (χ²) ou modalidade (especificidade).'),
                ('Ctr1, Ctr2, Ctr3', 'Contribuição (%) do elemento para a formação do fator; a soma de cada coluna, por tipo, é 100.'),
                ('Cos2_1, Cos2_2, Cos2_3', 'Qualidade da representação (0 a 1): quanto da posição do elemento é explicada pelo fator.')],
        }.get(key, [])
        return about + [('Escopo', scope + (f' (filtro: "{query}")' if query and scope != 'Tabela completa' else '')),
                        ('Data', local_time(now()))]

    def export_revision(self):
        p = self.pages['revisions']; idx = p['table'].currentIndex()
        if not idx.isValid():
            return
        rid = p['model'].rows[p['proxy'].mapToSource(idx).row()]['Revisão']; rev = self.project.revision(rid)
        export_rows(self, rev['columns'], rev['rows'], f'revisao_{rid}')

    def report(self):
        if not self.project.has_lexical():
            self.ensure_lexical(self.report); return
        path, _ = QFileDialog.getSaveFileName(self, 'Relatório do corpus', 'relatorio_corpus.txt', 'TXT (*.txt)')
        if path:
            self.safe(lambda: Path(path).write_text(self.project.report(), encoding='utf-8'))
            self.project.log('Gerar relatório padrão', Path(path).name)

    def decision(self):
        title, ok = QInputDialog.getText(self, 'Decisão metodológica', 'Decisão:')
        if not ok or not title.strip():
            return
        reason, ok = QInputDialog.getMultiLineText(self, 'Justificativa', 'Justificativa do pesquisador:')
        if not ok:
            return
        self.project.decide(title, reason, 'Pesquisador'); self.project.log('Registrar decisão', title); self.changed(text=False); self.refresh()

    def closeEvent(self, event):
        if self.guard():
            self.recovery.unlink(missing_ok=True); self.pool.waitForDone(3000); event.accept()
        else:
            event.ignore()


_SVG_CACHE = {}


def svg_pixmap(path, height, ink=None):
    """Desenha um SVG na altura pedida e na resolução da tela (nítido em qualquer escala). ink troca o preto das
    letras por outra cor (versão clara do logo para temas escuros), sem mexer nas máscaras do desenho."""
    key = (str(path), int(height), ink)
    if key in _SVG_CACHE:
        return _SVG_CACHE[key]
    from PySide6.QtSvg import QSvgRenderer
    try:
        data = Path(path).read_text(encoding='utf-8')
    except OSError:
        return QPixmap()
    if ink:
        data = ''.join(part if part.startswith('<mask') else part.replace('#000000', ink)
                       for part in re.split(r'(<mask\b.*?</mask>)', data, flags=re.S))
    renderer = QSvgRenderer(QByteArray(data.encode('utf-8')))
    box = renderer.viewBoxF()
    if not renderer.isValid() or box.height() <= 0:
        return QPixmap()
    app = QApplication.instance(); dpr = app.devicePixelRatio() if app else 1.0
    width = height * box.width() / box.height()
    pm = QPixmap(max(1, round(width * dpr)), max(1, round(height * dpr))); pm.fill(Qt.transparent)
    painter = QPainter(pm); painter.setRenderHint(QPainter.Antialiasing); painter.setRenderHint(QPainter.SmoothPixmapTransform)
    renderer.render(painter); painter.end(); pm.setDevicePixelRatio(dpr)
    _SVG_CACHE[key] = pm
    return pm


def brand_pixmap(height, dark=False):
    """Logo completo do GraphoriText na altura pedida, desenhado do SVG (letras claras nos temas escuros).
    Os PNG ficam como reserva, caso o SVG não possa ser lido."""
    pm = svg_pixmap(ASSETS / 'logo_graphoritext.svg', height, '#ECEEF1' if dark else None)
    if pm.isNull():
        pm = QPixmap(str(ASSETS / ('logo_completa_branca.png' if dark else 'logo_completa.png')))
        pm = pm.scaledToHeight(height, Qt.SmoothTransformation) if not pm.isNull() else pm
    return pm


def migrate_old_settings():
    """Traz, uma única vez, as preferências e a recuperação automática gravadas pelas versões até 0.9.0."""
    new, old = QSettings('Graphori', 'GraphoriText'), QSettings(LEGACY, LEGACY)
    if not new.value('preferencias_antigas_trazidas', False) and not new.value('migrado_de_' + LEGACY.lower(), False):
        for key in old.allKeys():
            if not new.contains(key):
                new.setValue(key, old.value(key))
        new.setValue('preferencias_antigas_trazidas', True)
    base = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
    antigo = base.parent.parent / LEGACY / LEGACY / f'recovery.{LEGACY.lower()}'
    if antigo.exists() and not (base / 'recovery.graphoritext').exists():
        try:
            base.mkdir(parents=True, exist_ok=True); (base / 'recovery.graphoritext').write_bytes(antigo.read_bytes())
        except OSError:
            pass


def install_translations(app):
    """Botões e janelas padrão do Qt (Salvar, Cancelar, Sim, Não…) em português."""
    from PySide6.QtCore import QTranslator, QLibraryInfo, QLocale
    tr = QTranslator(app)
    if tr.load(QLocale('pt_BR'), 'qtbase', '_', QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(tr); app._qt_pt = tr
    return tr


def main():
    import multiprocessing
    multiprocessing.freeze_support()  # necessário no executável Windows (processos de cálculo)
    if len(sys.argv) >= 3 and sys.argv[1] == '--autoteste':
        import os
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        fonts = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts')
        if os.path.isdir(fonts):
            os.environ.setdefault('QT_QPA_FONTDIR', fonts)
        import autoteste
        sys.exit(autoteste.run(sys.argv[2]))
    app = QApplication(sys.argv); app.setOrganizationName('Graphori'); app.setApplicationName('GraphoriText')
    migrate_old_settings()
    install_translations(app)
    app.setWindowIcon(QIcon(str(ASSETS / 'logo.png')))
    window = MainWindow(); window.show(); sys.exit(app.exec())


if __name__ == '__main__':
    main()
