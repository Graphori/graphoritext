"""Início do projeto e entrada de material em qualquer estágio da pesquisa."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QDialog, QDialogButtonBox, QComboBox,
                               QFileDialog, QMessageBox, QCheckBox, QTableView, QListWidget, QListWidgetItem, QRadioButton,
                               QButtonGroup, QGridLayout, QPlainTextEdit)

import fichas
import ingest
import notebooklm
from tables import TableModel
from ui_common import heading, card, primary, button, PromptDialog, fit_window

ASSETS = Path(__file__).resolve().parent / 'assets'

MATERIALS = [
    ('documentos', 'Documentos brutos', 'PDF, Word (DOCX) ou TXT — cada arquivo é um texto. PDF digitalizado pode passar por OCR local.'),
    ('consolidado', 'Arquivo consolidado', 'Um TXT/DOCX/PDF com vários textos separados por cabeçalhos **** *id_… (inclusive a saída preparada no NotebookLM).'),
    ('tabela', 'Tabela estruturada', 'XLSX ou CSV com uma linha por texto, uma coluna de texto e colunas de variáveis.'),
    ('iramuteq', 'Corpus IRaMuTeQ já preparado', 'TXT no formato IRaMuTeQ. Você pode declarar que os compostos já foram unidos e seguir para validação e análise.'),
    ('resultado', 'Resultado ou gráfico externo', 'SVG ou PNG produzido por outro programa (ex.: IRaMuTeQ) para edição da apresentação.'),
]


class ImportWizard(QDialog):
    def __init__(self, window, mode='documentos'):
        super().__init__(window); self.window = window; self.paths = []; self.interp = None; self.table_opts = {}
        self.setWindowTitle('Importar material'); fit_window(self, 1100, 760)
        lay = QVBoxLayout(self)
        lay.addWidget(heading('Que material você tem?', 'Escolha o tipo e a intenção. O GraphoriText lê o material, mostra como o interpretou e só '
                              'importa depois da sua confirmação. Nada é enviado para fora do computador.'))
        grid = QGridLayout(); lay.addLayout(grid); self.group = QButtonGroup(self)
        for i, (key, title, text) in enumerate(MATERIALS):
            rb = QRadioButton(title); rb.setProperty('key', key); rb.setToolTip(text); self.group.addButton(rb, i)
            d = QLabel(text); d.setObjectName('Muted'); d.setWordWrap(True)
            grid.addWidget(rb, (i // 2) * 2, i % 2); grid.addWidget(d, (i // 2) * 2 + 1, i % 2)
            if key == mode:
                rb.setChecked(True)
        self.group.buttonToggled.connect(lambda *_: self.mode_changed())
        row = QHBoxLayout(); lay.addLayout(row)
        row.addWidget(QLabel('Intenção:')); self.intent = QComboBox(); self.intent.addItems(['Preparar e analisar', 'Validar e exportar para o IRaMuTeQ', 'Somente consultar'])
        row.addWidget(self.intent); row.addSpacing(20)
        self.pick = primary('Selecionar arquivos…', self.select); row.addWidget(self.pick)
        self.prompt = button('Prompt NotebookLM (preparar consolidado)', lambda: PromptDialog(self, 'Preparar corpus consolidado — NotebookLM',
                                                                                            notebooklm.AVISO_IA + '\n\nUse o prompt no NotebookLM com o documento; importe aqui o TXT gerado.',
                                                                                            notebooklm.PROMPT_CORPUS).exec())
        row.addWidget(self.prompt)
        self.ocr = QComboBox(); self.ocr.addItems(['OCR automático por página (local)', 'Sem OCR']); row.addWidget(self.ocr); row.addStretch()
        self.files = QLabel('Nenhum arquivo selecionado.'); self.files.setWordWrap(True); self.files.setObjectName('Muted'); lay.addWidget(self.files)
        self.tableopts = QWidget(); tf = QHBoxLayout(self.tableopts); tf.setContentsMargins(0, 0, 0, 0)
        self.sheet = QComboBox(); self.idcol = QComboBox(); self.textcol = QComboBox()
        for lab, w in [('Aba', self.sheet), ('Coluna de ID', self.idcol), ('Coluna de texto', self.textcol)]:
            tf.addWidget(QLabel(lab)); tf.addWidget(w, 1)
        self.sheet.currentIndexChanged.connect(self.load_sheet); lay.addWidget(self.tableopts)
        row2 = QHBoxLayout(); lay.addLayout(row2)
        self.read = primary('Ler e interpretar', self.interpret); row2.addWidget(self.read); row2.addStretch()
        self.summary = QPlainTextEdit(); self.summary.setReadOnly(True); self.summary.setMaximumHeight(120); lay.addWidget(self.summary)
        self.preview = QTableView(); self.preview.setAlternatingRowColors(True); self.preview.verticalHeader().setDefaultSectionSize(26); lay.addWidget(self.preview, 1)
        hint = QLabel('Você pode corrigir IDs diretamente na prévia (duplo clique). Nenhum ID é renumerado automaticamente.'); hint.setObjectName('Muted'); lay.addWidget(hint)
        opts = QHBoxLayout(); lay.addLayout(opts)
        self.declare = QCheckBox('Material já preparado: preservar compostos existentes (não repetir transformações)'); opts.addWidget(self.declare)
        self.append = QComboBox(); self.append.addItems(['Substituir o corpus atual', 'Acrescentar ao corpus atual']); opts.addWidget(self.append)
        from stopwords import LANGUAGES
        opts.addWidget(QLabel('Idioma do corpus:'))
        self.language = QComboBox(); self.language.addItem('Selecione…', '')
        for code, label in LANGUAGES.items():
            self.language.addItem(label, code)
        cur = window.project.data.get('language') or ''
        if cur:
            self.language.setCurrentIndex(self.language.findData(cur))
        self.language.setToolTip('Obrigatório. Ajusta a lista de palavras vazias (stopwords) e as regras de detecção de erros e variantes.')
        self.language.currentIndexChanged.connect(lambda *_: self.interp and self.revalidate()); opts.addWidget(self.language)
        self.append.currentIndexChanged.connect(lambda *_: self.interp and self.revalidate())
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.button(QDialogButtonBox.Ok).setText('Confirmar e importar')
        bb.accepted.connect(self.confirm); bb.rejected.connect(self.reject); lay.addWidget(bb); self.ok = bb.button(QDialogButtonBox.Ok)
        self.mode_changed()

    def mode(self):
        b = self.group.checkedButton(); return b.property('key') if b else 'documentos'

    def mode_changed(self):
        m = self.mode()
        self.prompt.setVisible(m == 'consolidado'); self.ocr.setVisible(m in ('documentos', 'consolidado'))
        self.tableopts.setVisible(m == 'tabela'); self.read.setVisible(m != 'resultado')
        self.declare.setChecked(m == 'iramuteq'); self.ok.setEnabled(m == 'resultado' and bool(self.paths))
        self.paths = []; self.files.setText('Nenhum arquivo selecionado.'); self.interp = None; self.summary.clear(); self.preview.setModel(None)

    def select(self):
        m = self.mode()
        filters = {'documentos': 'Documentos (*.pdf *.docx *.txt *.xlsx *.csv)', 'consolidado': 'Consolidado (*.txt *.docx *.pdf)',
                   'tabela': 'Tabelas (*.xlsx *.csv *.tsv *.txt)', 'iramuteq': 'Corpus IRaMuTeQ (*.txt)', 'resultado': 'Gráficos (*.svg *.png *.jpg *.jpeg)'}[m]
        if m in ('documentos',):
            paths, _ = QFileDialog.getOpenFileNames(self, 'Selecionar arquivos', '', filters)
        else:
            p, _ = QFileDialog.getOpenFileName(self, 'Selecionar arquivo', '', filters); paths = [p] if p else []
        if not paths:
            return
        self.set_paths(paths)

    def set_paths(self, paths):
        self.paths = [str(p) for p in paths]
        kind, desc = ingest.detect_material(self.paths)
        self.files.setText(f'{len(self.paths)} arquivo(s): ' + ', '.join(Path(p).name for p in self.paths[:6]) + ('…' if len(self.paths) > 6 else '') +
                           f'\nDetecção automática: {desc}' + ('' if kind in (self.mode(), 'desconhecido') or (kind == 'documentos' and self.mode() == 'consolidado')
                                                               else f'  ⚠ O tipo escolhido difere do detectado ({kind}). Confira.'))
        if self.mode() == 'tabela':
            self.sheet.blockSignals(True); self.sheet.clear(); self.sheet.addItems([s or '(única)' for s in ingest.sheet_names(self.paths[0])]); self.sheet.blockSignals(False)
            self.load_sheet()
        self.ok.setEnabled(self.mode() == 'resultado')

    def load_sheet(self):
        if not self.paths:
            return
        s = self.sheet.currentText(); s = '' if s == '(única)' else s
        try:
            a = ingest.analyze_sheet(self.paths[0], s)
        except Exception as e:
            self.summary.setPlainText(str(e)); return
        self.idcol.clear(); self.idcol.addItems(['(gerar IDs sequenciais 001, 002…)'] + a['columns'])
        if a['id_column']:
            self.idcol.setCurrentText(a['id_column'])
        self.textcol.clear(); self.textcol.addItems(a['columns']); self.textcol.setCurrentText(a['text_column'])
        self.summary.setPlainText(f"{a['rows']} linhas. Coluna de texto sugerida pelo maior tamanho médio: {a['text_column']} "
                                  f"({a['means'][a['text_column']]:.0f} caracteres). Confira a sugestão.")

    def options(self):
        o = dict(ocr='nunca' if self.ocr.currentIndex() == 1 else 'auto')
        if self.mode() == 'tabela':
            s = self.sheet.currentText(); o.update(sheet='' if s == '(única)' else s, text_column=self.textcol.currentText(),
                                                   id_column='' if self.idcol.currentIndex() == 0 else self.idcol.currentText())
        return o

    def interpret(self):
        if not self.paths:
            QMessageBox.information(self, 'Importar', 'Selecione os arquivos primeiro.'); return
        mode = self.mode(); paths = list(self.paths); opts = self.options()
        self.summary.setPlainText('Lendo arquivos em segundo plano…'); self.read.setEnabled(False)

        def done(it):
            self.read.setEnabled(True); self.show_interp(it)

        def failed():
            self.read.setEnabled(True); self.summary.setPlainText('Leitura não concluída. Nada foi importado.')
        heavy = sum(Path(p).stat().st_size for p in paths) * (4 if any(str(p).lower().endswith('.pdf') for p in paths) else 1)
        self.window.run_engine('ingest', 'interpret', (paths, mode, opts), done, 'Lendo e interpretando material', failed, size=heavy)

    def show_interp(self, it):
        self.interp = it
        model = TableModel(it.columns, it.rows, 'preview', editable=('ID',), on_edit=self.edit_id, parent=self)
        self.preview.setModel(model); model.dataChanged.connect(lambda *_: self.revalidate())
        for j, c in enumerate(it.columns):
            self.preview.setColumnWidth(j, 520 if c == 'Texto' else 130)
        self.revalidate()
        if it.prepared_hint:
            self.declare.setChecked(True)

    def edit_id(self, row, column, value):
        return bool(value.strip())

    def revalidate(self):
        it = self.interp
        from core import validate_ids
        issues = [i for i in it.issues if not i.startswith('IDs vazios')]
        try:
            validate_ids(it.rows); ok = True
        except ValueError as e:
            issues.insert(0, str(e)); ok = False
        if self.append.currentIndex() == 1:
            existing = {str(r.get('ID')) for r in self.window.project.data['rows']}
            clash = sorted(existing & {str(r['ID']) for r in it.rows})
            if clash:
                issues.insert(0, 'IDs já existentes no corpus atual: ' + ', '.join(clash[:20])); ok = False
        text = it.description + '\n' + ('\n'.join('• ' + i for i in issues) if issues else '• Nenhuma pendência de identificação.')
        if it.failures:
            text += '\nFalhas de leitura (arquivos não incluídos):\n' + '\n'.join('  - ' + f for f in it.failures)
        if it.prepared_hint:
            text += '\n' + it.prepared_hint
        if not self.language.currentData():
            text += '\n• Escolha o idioma do corpus (abaixo, à direita) para poder importar.'; ok = False
        self.summary.setPlainText(text); self.ok.setEnabled(ok and bool(it.rows))
        if not ok:
            self.ok.setToolTip('Corrija os IDs na prévia (duplo clique) antes de importar.')
        return ok

    def confirm(self):
        if self.mode() == 'resultado':
            self.accept(); return
        if not self.interp or not self.revalidate():
            return
        self.accept()


class FichasDialog(QDialog):
    """Vincula campos de fichas NotebookLM (TXT) às linhas do corpus pelo ID."""

    def __init__(self, window):
        super().__init__(window); self.window = window; self.fichas = []
        self.setWindowTitle('Fichas documentais (NotebookLM) → variáveis'); fit_window(self, 820, 640)
        lay = QVBoxLayout(self)
        lay.addWidget(heading('Fichas documentais', 'Importe fichas TXT produzidas a partir do prompt de extração bibliométrica. '
                              'O ID da ficha liga-a ao texto de mesmo ID; os campos escolhidos viram variáveis. A ficha nunca substitui o texto.'))
        row = QHBoxLayout(); lay.addLayout(row)
        row.addWidget(primary('Selecionar fichas TXT…', self.pick))
        row.addWidget(button('Ver prompt de extração', lambda: PromptDialog(self, 'Extração bibliométrica — NotebookLM', notebooklm.AVISO_IA +
                                                                             '\n\nUse um PDF por vez e salve o TXT com o número do PDF.', notebooklm.PROMPT_FICHA_BIBLIOMETRICA).exec()))
        row.addStretch()
        self.fields = QListWidget(); lay.addWidget(self.fields, 1)
        self.over = QCheckBox('Substituir valores já existentes nas variáveis (por padrão, divergências são apenas relatadas)'); lay.addWidget(self.over)
        self.report = QPlainTextEdit(); self.report.setReadOnly(True); self.report.setMaximumHeight(150); lay.addWidget(self.report)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.button(QDialogButtonBox.Ok).setText('Vincular campos escolhidos')
        bb.accepted.connect(self.apply); bb.rejected.connect(self.reject); lay.addWidget(bb)

    def pick(self, paths=None):
        if not paths:
            paths, _ = QFileDialog.getOpenFileNames(self, 'Fichas TXT', '', 'TXT (*.txt)')
        if not paths:
            return
        try:
            self.fichas = fichas.importar_fichas_notebook(paths)
        except Exception as e:
            QMessageBox.warning(self, 'Fichas', str(e)); return
        names = []
        for f in self.fichas:
            for k in f.campos:
                if k not in names:
                    names.append(k)
        self.fields.clear()
        for k in names:
            it = QListWidgetItem(k); it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if k in fichas.CAMPOS_VARIAVEIS_PADRAO else Qt.Unchecked); self.fields.addItem(it)
        avisos = [f'{f.arquivo}: {f.aviso_id}' for f in self.fichas if f.aviso_id]
        ids = {str(r.get('ID', '')).casefold() for r in self.window.project.data['rows']}
        match = sum(1 for f in self.fichas if f.id_documento.casefold() in ids)
        self.report.setPlainText(f'{len(self.fichas)} ficha(s); {match} com ID correspondente no corpus.' + ('\n' + '\n'.join(avisos) if avisos else ''))

    def chosen(self):
        return [self.fields.item(i).text() for i in range(self.fields.count()) if self.fields.item(i).checkState() == Qt.Checked]

    def apply(self):
        if not self.fichas or not self.chosen():
            return
        p = self.window.project
        cols, rows, rep = fichas.join_fichas(p.data['rows'], p.data['columns'], self.fichas, self.chosen(), self.over.isChecked())
        msg = (f"{rep['ligadas']} texto(s) vinculados. Sem ficha: {len(rep['sem_ficha'])}. Fichas sem texto: {', '.join(rep['fichas_sem_texto'][:15]) or 'nenhuma'}."
               + (f"\n{len(rep['conflitos'])} divergência(s) preservadas:\n" + '\n'.join(rep['conflitos'][:15]) if rep['conflitos'] else ''))
        if QMessageBox.question(self, 'Confirmar vínculo', msg + '\n\nAplicar? (pode ser desfeito com Ctrl+Z na tabela do corpus)') != QMessageBox.Yes:
            return
        self.window.structure_change(cols, rows, f'Vincular fichas NotebookLM ({len(self.chosen())} campos)', text=False)
        p.log('Vincular fichas documentais', msg.replace('\n', ' '))
        self.accept()


def convert_fichas(window):
    from fichas_xlsx import converter_txts_xlsx
    paths, _ = QFileDialog.getOpenFileNames(window, 'Fichas TXT ou ZIP', '', 'TXT ou ZIP (*.txt *.zip)')
    if not paths:
        return
    dest, _ = QFileDialog.getSaveFileName(window, 'Salvar planilha bibliométrica', 'base_bibliometrica.xlsx', 'Excel (*.xlsx)')
    if not dest:
        return

    class Flag:
        def __init__(self, fn): self.fn = fn
        def is_set(self): return self.fn()

    def work(progress, cancel):
        return converter_txts_xlsx(paths, dest, lambda p, m: progress(int(p)), Flag(cancel))

    def done(res):
        window.project.log('Converter fichas em XLSX', f"{res['registros']} registros; {res['referencias']} referências; destino {Path(res['destino']).name}")
        QMessageBox.information(window, 'Conversão concluída', f"{res['registros']} registro(s), {res['referencias']} referência(s), "
                                f"{res['duplicatas']} cópia(s) idêntica(s).\n{res['destino']}\nO projeto não foi alterado.")
    window.run_job(work, done, 'Convertendo fichas em XLSX', cancellable=True)


def enumerate_pdfs(window):
    paths, _ = QFileDialog.getOpenFileNames(window, 'PDFs a numerar', '', 'PDF (*.pdf)')
    if not paths:
        return
    dest = QFileDialog.getExistingDirectory(window, 'Pasta de destino das cópias numeradas')
    if not dest:
        return
    try:
        mapping = fichas.enumerar_pdfs(paths, dest, copiar=True)
    except Exception as e:
        QMessageBox.warning(window, 'Numerar PDFs', str(e)); return
    window.project.data.setdefault('file_map', []).extend(mapping)
    window.project.log('Numerar PDFs', f'{len(mapping)} cópias em {dest}; originais preservados')
    window.changed(text=False)
    if QMessageBox.question(window, 'Numerar PDFs', f'{len(mapping)} PDF(s) copiados como 001.pdf, 002.pdf… (originais intactos).\n'
                            'Importar agora as cópias numeradas como documentos (ID = número)?') == QMessageBox.Yes:
        window.import_material('documentos', [m['caminho'] for m in mapping])


class HomePage(QWidget):
    def __init__(self, window):
        super().__init__(); self.window = window
        lay = QVBoxLayout(self)
        top = QHBoxLayout(); lay.addLayout(top)
        self.brand = QLabel(); self.brand.setToolTip('GraphoriText — um projeto Graphori'); top.addWidget(self.brand)
        sub = QLabel('Ambiente local de pesquisa textual: dados, preparação, análises, resultados e gráficos no mesmo projeto.')
        sub.setObjectName('Muted'); sub.setWordWrap(True); top.addWidget(sub, 1); self.set_dark(False)
        c, cl = card(); lay.addWidget(c)
        t = QLabel('Estado do projeto'); t.setObjectName('H2'); cl.addWidget(t)
        self.state = QLabel(); self.state.setWordWrap(True); self.state.setTextInteractionFlags(Qt.TextSelectableByMouse); cl.addWidget(self.state)
        lay.addWidget(heading('Começar pelo estágio em que você está', '', 'H2'))
        grid = QGridLayout(); lay.addLayout(grid)
        items = [(t, d, (lambda _=False, k=k: window.import_material(k))) for k, t, d in MATERIALS]
        items.append(('Abrir projeto salvo', 'Continuar de onde parou: revisões, decisões, resultados e camadas são restaurados.', lambda _=False: window.open_project()))
        for i, (title, text, fn) in enumerate(items):
            c, cl = card(); t = QLabel(title); t.setObjectName('H2'); t.setWordWrap(True); cl.addWidget(t)
            d = QLabel(text); d.setObjectName('Muted'); d.setWordWrap(True); cl.addWidget(d, 1)
            b = button('Começar' if i < len(MATERIALS) else 'Abrir…', fn); cl.addWidget(b, 0, Qt.AlignLeft)
            grid.addWidget(c, i // 3, i % 3)
        row = QGridLayout(); lay.addLayout(row)
        for i, (t, f) in enumerate([('Abrir corpus de exemplo', window.example), ('Fichas NotebookLM → variáveis', lambda: FichasDialog(window).exec()),
                                    ('Converter fichas TXT/ZIP em XLSX', lambda: convert_fichas(window)), ('Numerar PDFs (001, 002…)', lambda: enumerate_pdfs(window))]):
            row.addWidget(button(t, f), i // 2, i % 2)
        lay.addStretch()


    def set_dark(self, dark):
        from app import brand_pixmap
        self.brand.setPixmap(brand_pixmap(64, dark))
    def sync(self):
        p = self.window.project; d = p.data
        if not d['rows']:
            self.state.setText('Nenhum corpus no projeto. Escolha abaixo o tipo de material.'); return
        st, det = p.preparation_state(); nst, ndet = p.normalization_state()
        pend = p.pending_items()
        src = d.get('source') or {}
        self.state.setText(
            f"<b>{len(d['rows'])}</b> textos • <b>{len(p.variables())}</b> variáveis • origem: {src.get('file', '—')} (revisão {src.get('revision', '—')})<br>"
            f"Base ativa das análises: <b>{p.active_base()}</b><br>"
            f"Compostos: {st} — {det}<br>Normalização: {nst} — {ndet}<br>"
            f"Análises: {len(d['analyses'])} • Gráficos: {len(d['charts'])} • Revisões guardadas: {len(d['revisions'])}<br>"
            + ('<b>Precisa de revisão:</b><br>' + '<br>'.join('• ' + x for x in pend) if pend else 'Nenhum item pendente.'))
