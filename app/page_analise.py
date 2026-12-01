"""Escolha do método, seleção de termos por execução e resultados rastreáveis."""
import copy
import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QSpinBox, QTableView, QTabWidget,
                               QDialog, QDialogButtonBox, QComboBox, QMessageBox, QGridLayout, QSplitter, QPlainTextEdit,
                               QAbstractItemView)

from core import local_time
from tables import TableModel, TableProxy
from ui_common import heading, card, primary, button, export_rows, PagedPanel, fit_window

METHODS = {
    'estatisticas': dict(title='Estatísticas textuais', ready=True, charts=['zipf'],
                         text='Textos, ocorrências, formas, hápax e a distribuição de frequências (Zipf). Usa todas as palavras do corpus.'),
    'frequências': dict(title='Frequências de formas', ready=True, charts=['frequências'],
                        text='Contagem de ocorrências e número de textos de cada forma selecionada. Gráfico de barras.'),
    'nuvem': dict(title='Nuvem de palavras', ready=True, charts=['nuvem'],
                  text='As palavras selecionadas mais frequentes, com tamanho proporcional à frequência.'),
    'similitude': dict(title='Similitude (coocorrência em segmentos)', ready=True, charts=['similitude'],
                       text='Grafo de coocorrência dos termos selecionados em segmentos de ~40 palavras; árvore máxima ou limiar, '
                            'comunidades e halos. Método próprio do GraphoriText, documentado.'),
    'chd': dict(title='CHD — Classificação Hierárquica Descendente', ready=True, charts=['dendrograma', 'afc'],
                text='Método de Reinert sobre segmentos de texto: classes de vocabulário, dendrograma com as palavras de cada classe '
                     '(χ²), segmentos típicos e AFC das classes.'),
    'nucleo': dict(title='Órbita lexical (núcleo de associação)', ready=True, charts=['nucleo'],
                   text='Escolha uma palavra ou um grupo de palavras (o núcleo) e veja quais palavras aparecem junto dele nos '
                        'segmentos de texto mais do que o acaso explicaria (χ², p). Gráfico: o núcleo no centro e as associadas em volta. '
                        'Análise própria do GraphoriText (não existe no IRaMuTeQ).'),
    'especificidades': dict(title='Especificidades e AFC', ready=True, charts=['afc'],
                            text='Compara as modalidades de uma variável (ex.: tipo de documento): palavras sobre e sub-representadas '
                                 '(lei hipergeométrica) e plano fatorial (AFC).'),
}


def table_panel(window, columns, rows, key, on_check=None):
    """Painel de tabela simples (mantido da 0.4 para a seleção de termos)."""
    panel = QWidget(); layout = QVBoxLayout(panel); layout.setContentsMargins(0, 0, 0, 0); bar = QHBoxLayout(); layout.addLayout(bar)
    search = QLineEdit(); search.setPlaceholderText('Pesquisar termos…'); search.setClearButtonEnabled(True); bar.addWidget(search)
    model = TableModel(columns, rows, key, on_check, panel); proxy = TableProxy(panel); proxy.setSourceModel(model)
    table = QTableView(); table.setModel(proxy)
    # Sem ordenação inicial: a lista já vem por frequência; ordenar 60 mil linhas chamando o
    # Python a cada comparação levava ~5 s para abrir a janela.
    table.horizontalHeader().setSortIndicator(-1, Qt.AscendingOrder); table.setSortingEnabled(True)
    table.setAlternatingRowColors(True); table.setWordWrap(False); table.verticalHeader().setDefaultSectionSize(28); layout.addWidget(table)
    for j, c in enumerate(columns):
        table.setColumnWidth(j, 300 if c in ('Termo', 'Palavra', 'Categoria', 'Origem') else 105)
    search.textChanged.connect(proxy.set_query)
    b = QPushButton('Exportar CSV / XLSX / TXT'); b.clicked.connect(lambda: export_rows(window, columns, model.rows, key)); bar.addWidget(b)
    return panel, model, proxy, bar


class TermSelectionDialog(QDialog):
    """Seleção exclusiva desta execução e deste método. Cancelar não altera nada."""

    def __init__(self, window, method='frequências', previous=None):
        super().__init__(window); self.window = window; self.method = method
        self.setWindowTitle(f"{METHODS[method]['title']} — termos e parâmetros desta execução"); fit_window(self, 1150, 760)
        layout = QVBoxLayout(self)
        import stopwords as S
        sw = S.ensure_list(window.project); self.stop = set(sw['words'])
        how = ('<b>Como usar:</b> as palavras marcadas entram nesta análise. As <b>palavras vazias (stopwords)</b> da lista '
               f'"{sw["source"]}" ({S.language_label(window.project.data.get("language"))}) estão na aba ao lado, <b>indicadas para remoção</b> '
               '(desmarcadas) — confira e marque as que quiser manter. Negações começam mantidas. Letras soltas também começam desmarcadas. '
               'Compostos nunca são stopwords. Clique em <b>Executar</b>; esta escolha vale só para esta execução e nada é apagado do corpus.')
        if method == 'similitude':
            how += (' <br><b>Atenção:</b> o grafo mostra apenas as palavras <b>mais frequentes</b> entre as marcadas — '
                    'quantas, você define em <b>Máx. termos</b>.')
        elif method == 'chd':
            how += (' <br><b>CHD:</b> as palavras marcadas são as <b>formas ativas</b> que definem as classes. O corpus é dividido em '
                    'segmentos de texto; classes com menos segmentos que o tamanho mínimo não são mantidas (os segmentos ficam '
                    '"não classificados"). Uma boa CHD costuma classificar <b>75% ou mais</b> dos segmentos.')
        elif method == 'especificidades':
            how += ' <br><b>Especificidades:</b> escolha abaixo a <b>variável</b> cujas modalidades serão comparadas.'
        elif method == 'nucleo':
            how += (' <br><b>Órbita lexical:</b> escreva abaixo, em <b>Núcleo</b>, a palavra ou as palavras do grupo (separadas por '
                    'vírgula; ex.: <i>masculinidade, masculinidades</i>). Elas contam como uma coisa só: um segmento “tem o núcleo” se contém '
                    'qualquer uma delas. As palavras <b>marcadas</b> na lista são as candidatas a se associar ao núcleo.')
        note = QLabel(how); note.setWordWrap(True); note.setTextFormat(Qt.RichText); note.setObjectName('Guide')
        layout.addWidget(note); self.note = note
        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QToolButton
        tb = QToolButton(); tb.setObjectName('SpaceToggle'); tb.setCheckable(True); tb.setText('Ampliar planilha')
        tb.setToolTip('Esconde as instruções acima para a lista de palavras ocupar mais espaço. Clique de novo para mostrar.')
        hidden = str(QSettings().value('layout/termos/ampliar', 'false')).lower() == 'true'

        def toggle(on):
            note.setVisible(not on); tb.setText('Mostrar instruções' if on else 'Ampliar planilha'); QSettings().setValue('layout/termos/ampliar', on)
        tb.toggled.connect(toggle); tb.setChecked(hidden); toggle(hidden); self.space_btn = tb
        vocab = window.project.vocabulary()
        default_min = 1 if method in ('frequências', 'nuvem') else 3
        def stop(w):
            return '_' not in w and w in self.stop

        def category(r):
            w = r['Palavra']
            if stop(w):
                return 'Negação — mantida; desmarque se quiser' if S.is_negation(w) else 'Palavra vazia — indicada para remoção'
            return ('Algarismo isolado — indicado para remoção' if w.isdigit() else 'Letra isolada — indicada para remoção') if len(w) == 1 else r['Categoria']
        self.rows = [dict(r, Categoria=category(r),
                          Selecionada=(not stop(r['Palavra']) or S.is_negation(r['Palavra'])) and len(r['Palavra']) > 1 and r['Frequência'] >= default_min)
                     for r in vocab]
        self.stop_removed = lambda: sorted(r['Palavra'] for r in self.rows if stop(r['Palavra']) and not r['Selecionada'])
        if previous:
            sel = previous.get('selected', {})
            for r in self.rows:
                if r['Palavra'] in sel:
                    r['Selecionada'] = bool(sel[r['Palavra']])
        self.tabs = QTabWidget(); layout.addWidget(self.tabs, 1); self.panels = []; self.tabs.setCornerWidget(self.space_btn)
        for title, functional in [('Palavras para a análise', False), ('Palavras vazias (stopwords) — indicadas para remoção', True)]:
            rows = [r for r in self.rows if stop(r['Palavra']) == functional]
            panel, model, proxy, bar = table_panel(window, ['Selecionada', 'Palavra', 'Frequência', 'Textos', 'Categoria'], rows, 'analysis_terms')
            model.on_check = lambda *_: self.update_count()
            for label, value in [('Marcar as listadas', True), ('Desmarcar as listadas', False)]:
                b = QPushButton(label); b.clicked.connect(lambda checked=False, m=model, p=proxy, v=value: self.mark(m, p, v)); bar.addWidget(b)
            b = QPushButton('Importar seleção…'); b.setToolTip('Traz de volta uma lista exportada e editada fora do programa: coluna Palavra '
                                                               'e coluna Selecionada (Sim/Não), ou só uma lista de palavras para marcar ou desmarcar.')
            b.clicked.connect(self.import_selection); bar.addWidget(b)
            self.tabs.addTab(panel, title); self.panels.append((model, proxy))
        form = QHBoxLayout(); layout.addLayout(form)
        self.minimum = QSpinBox(); self.minimum.setRange(1, 100000000); self.minimum.setValue(default_min)
        form.addWidget(QLabel('Frequência mínima:')); form.addWidget(self.minimum)
        b = QPushButton('Desmarcar abaixo do mínimo'); b.clicked.connect(self.apply_minimum); form.addWidget(b)
        self.top = QSpinBox(); self.top.setRange(1, 500 if method == 'nuvem' else 60); self.top.setValue(150 if method == 'nuvem' else 12)
        self.classes = QSpinBox(); self.classes.setRange(2, 30); self.classes.setValue(10)
        self.classes.setToolTip('Número de classes terminais da divisão (como no IRaMuTeQ). As classes finais podem ser menos.')
        self.max_forms = QSpinBox(); self.max_forms.setRange(20, 20000); self.max_forms.setValue(3000 if method == 'chd' else 150)
        self.min_class = QSpinBox(); self.min_class.setRange(0, 1000000); self.min_class.setValue(0); self.min_class.setSpecialValueText('automático')
        self.variable = QComboBox(); self.variable.addItems(window.project.variables())
        self.size = QSpinBox(); self.size.setRange(5, 400); self.size.setValue(40)
        self.index = QComboBox(); self.index.addItems(['coocorrência', 'jaccard'])
        self.graph = QComboBox(); self.graph.addItems(['árvore máxima', 'limiar'])
        self.threshold = QSpinBox(); self.threshold.setRange(1, 100000); self.threshold.setValue(2)
        self.max_terms = QSpinBox(); self.max_terms.setRange(2, 300); self.max_terms.setValue(60)
        from PySide6.QtWidgets import QLineEdit, QCompleter
        self.core = QLineEdit(); self.core.setPlaceholderText('palavra ou palavras do núcleo, separadas por vírgula'); self.core.setMinimumWidth(260)
        comp = QCompleter([r['Palavra'] for r in vocab]); comp.setCaseSensitivity(Qt.CaseInsensitive); comp.setFilterMode(Qt.MatchContains)
        self.core.setCompleter(comp)
        self.min_cooc = QSpinBox(); self.min_cooc.setRange(1, 100000); self.min_cooc.setValue(3)
        self.min_cooc.setToolTip('Mínimo de segmentos em que a palavra aparece junto com o núcleo para ser testada')
        if method == 'frequências':
            form.addWidget(QLabel('Formas no gráfico:')); form.addWidget(self.top)
        elif method == 'nuvem':
            form.addWidget(QLabel('Palavras na nuvem (máx.):')); form.addWidget(self.top)
        elif method == 'chd':
            for lab, w in [('Segmento (palavras):', self.size), ('Classes terminais:', self.classes), ('Máx. formas ativas:', self.max_forms),
                           ('Tamanho mínimo da classe:', self.min_class)]:
                form.addWidget(QLabel(lab)); form.addWidget(w)
        elif method == 'especificidades':
            for lab, w in [('Variável:', self.variable), ('Formas no plano (AFC):', self.max_forms)]:
                form.addWidget(QLabel(lab)); form.addWidget(w)
        elif method == 'nucleo':
            for lab, w in [('Núcleo:', self.core), ('Segmento (palavras):', self.size), ('Coocorrência mínima:', self.min_cooc)]:
                form.addWidget(QLabel(lab)); form.addWidget(w)
        else:
            for lab, w in [('Segmento (palavras):', self.size), ('Índice:', self.index), ('Grafo:', self.graph),
                           ('Limiar:', self.threshold), ('Máx. termos no grafo:', self.max_terms)]:
                form.addWidget(QLabel(lab)); form.addWidget(w)
        form.addStretch()
        self.count = QLabel(); self.count.setObjectName('Muted'); form.addWidget(self.count)
        self.max_terms.valueChanged.connect(lambda *_: self.update_count()); self.top.valueChanged.connect(lambda *_: self.update_count())
        self.max_forms.valueChanged.connect(lambda *_: self.update_count())
        if previous:
            for key, w in [('minimum', self.minimum), ('top', self.top), ('size', self.size), ('threshold', self.threshold), ('max_terms', self.max_terms),
                           ('classes', self.classes), ('max_forms', self.max_forms), ('min_class', self.min_class)]:
                if key in previous:
                    w.setValue(int(previous[key]))
            for key, w in [('index', self.index), ('graph', self.graph), ('variable', self.variable)]:
                if key in previous:
                    w.setCurrentText(previous[key])
            if 'core' in previous:
                self.core.setText(', '.join(previous['core']))
            if 'min_cooc' in previous:
                self.min_cooc.setValue(int(previous['min_cooc']))
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText('Executar ' + {'chd': 'CHD', 'especificidades': 'especificidades e AFC', 'nuvem': 'nuvem de palavras',
                                                                   'nucleo': 'órbita lexical'}.get(
            method, METHODS[method]['title'].split(' ')[0].lower()))
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)
        self.update_count()

    def import_selection(self):
        """Aplica uma seleção de palavras editada fora do programa (com prévia)."""
        import table_import as TI
        path = TI.choose_file(self, 'Importar seleção de palavras')
        if not path:
            return
        got = TI.read_or_warn(self, path, [('Palavra', 'Forma', 'Termo', 'Stopword')])
        if not got:
            return
        cols, rows = got
        c_word = TI.find_col(cols, 'Palavra', 'Forma', 'Termo', 'Stopword')
        c_sel = TI.find_col(cols, 'Selecionada', 'Selecionado', 'Manter', 'Usar', 'Incluir', 'Marcada')
        default = None
        if not c_sel:
            box = QMessageBox(self); box.setWindowTitle('Importar seleção')
            box.setText('A planilha não tem a coluna “Selecionada”. O que fazer com as palavras da lista?')
            yes = box.addButton('Marcar (entram na análise)', QMessageBox.AcceptRole); no = box.addButton('Desmarcar (ficam fora)', QMessageBox.ActionRole)
            box.addButton('Cancelar', QMessageBox.RejectRole); box.exec()
            if box.clickedButton() not in (yes, no):
                return
            default = box.clickedButton() is yes
        by_word = {r['Palavra']: r for r in self.rows}; plan = []; changes = []; problems = []
        for i, r in enumerate(rows, 2):
            w = r.get(c_word, '').strip().lower()
            if not w:
                continue
            rec = by_word.get(w)
            if rec is None:
                problems.append(dict(Linha=i, Item=w, Situação='Palavra não está no vocabulário deste corpus.')); continue
            val = default if c_sel is None else TI.parse_bool(r.get(c_sel, ''))
            if val is None:
                problems.append(dict(Linha=i, Item=w, Situação=f'Valor não reconhecido em “{c_sel}”: “{r.get(c_sel)}”. Use Sim ou Não.')); continue
            if bool(rec['Selecionada']) != val:
                plan.append((rec, val)); changes.append(dict(Linha=i, Item=w, Campo='Selecionada', Antes='Sim' if rec['Selecionada'] else 'Não', Depois='Sim' if val else 'Não'))
        from pathlib import Path
        if not TI.preview(self, 'Importar seleção de palavras', f'Arquivo: <b>{Path(path).name}</b>. Vale só para esta execução.', changes, problems):
            return
        for rec, val in plan:
            rec['Selecionada'] = val
        for model, proxy in self.panels:
            if model.rowCount():
                model.dataChanged.emit(model.index(0, 0), model.index(model.rowCount() - 1, 0), [Qt.CheckStateRole])
        self.window.project.log('Importar seleção de palavras', f'{Path(path).name}: {len(plan)} alteração(ões) ({METHODS[self.method]["title"]})')
        self.update_count()

    def update_count(self):
        n = sum(1 for r in self.rows if r['Selecionada'])
        if self.method == 'similitude':
            self.count.setText(f'{n:,} palavra(s) marcada(s) • o grafo usará as {min(n, self.max_terms.value())} mais frequentes'.replace(',', '.'))
        elif self.method == 'chd':
            self.count.setText(f'{n:,} palavra(s) marcada(s) • até {min(n, self.max_forms.value()):,} formas ativas'.replace(',', '.'))
        elif self.method == 'especificidades':
            self.count.setText(f'{n:,} palavra(s) marcada(s) • comparadas entre as modalidades da variável escolhida'.replace(',', '.'))
        elif self.method == 'nuvem':
            self.count.setText(f'{n:,} palavra(s) marcada(s) • a nuvem usa as {min(n, self.top.value())} mais frequentes'.replace(',', '.'))
        else:
            self.count.setText(f'{n:,} palavra(s) marcada(s) • o gráfico mostra as {min(n, self.top.value())} mais frequentes'.replace(',', '.'))

    def mark(self, model, proxy, value):
        for i in range(proxy.rowCount()):
            model.rows[proxy.mapToSource(proxy.index(i, 0)).row()]['Selecionada'] = value
        if model.rowCount():
            model.dataChanged.emit(model.index(0, 0), model.index(model.rowCount() - 1, 0), [Qt.CheckStateRole])
        self.update_count()

    def apply_minimum(self):
        for row in self.rows:
            if row['Frequência'] < self.minimum.value():
                row['Selecionada'] = False
        for model, proxy in self.panels:
            if model.rowCount():
                model.dataChanged.emit(model.index(0, 0), model.index(model.rowCount() - 1, 0), [Qt.CheckStateRole])
        self.update_count()

    def configuration(self):
        conf = dict(method=self.method, selected={r['Palavra']: r['Selecionada'] for r in self.rows}, minimum=self.minimum.value(),
                    stopwords_removed=len(self.stop_removed()))
        if self.method in ('frequências', 'nuvem'):
            conf['top'] = self.top.value()
        elif self.method == 'chd':
            conf.update(size=self.size.value(), classes=self.classes.value(), max_forms=self.max_forms.value(), min_class=self.min_class.value())
        elif self.method == 'especificidades':
            conf.update(variable=self.variable.currentText(), max_forms=self.max_forms.value())
        elif self.method == 'nucleo':
            core = [w.strip().lower().replace(' ', '_') if w.strip().lower() not in {r['Palavra'] for r in self.rows} else w.strip().lower()
                    for w in self.core.text().split(',') if w.strip()]
            conf.update(core=core, size=self.size.value(), min_cooc=self.min_cooc.value())
        else:
            conf.update(size=self.size.value(), index=self.index.currentText(), graph=self.graph.currentText(),
                        threshold=self.threshold.value(), max_terms=self.max_terms.value())
        return conf


class AnalysisPage(QWidget):
    def __init__(self, window):
        super().__init__(); self.window = window
        lay = QVBoxLayout(self)
        lay.addWidget(heading('Escolher análise', 'Escolha o método primeiro: os termos, classes e parâmetros exibidos a seguir pertencem só '
                              'a essa execução. Configurações não são compartilhadas entre métodos.'))
        self.base = QLabel(); self.base.setObjectName('Muted'); self.base.setWordWrap(True); lay.addWidget(self.base)
        grid = QGridLayout(); lay.addLayout(grid); self.reuse = {}
        for i, (key, m) in enumerate(METHODS.items()):
            c, cl = card(); grid.addWidget(c, i // 3, i % 3)
            t = QLabel(m['title']); t.setObjectName('H2'); t.setWordWrap(True); cl.addWidget(t)
            d = QLabel(m['text']); d.setWordWrap(True); d.setObjectName('Muted'); cl.addWidget(d)
            row = QHBoxLayout(); cl.addLayout(row)
            b = primary('Configurar e executar', lambda _=False, k=key: window.analyze(k)); b.setEnabled(m['ready']); row.addWidget(b)
            if m['ready']:
                r = button('Reutilizar anterior', lambda _=False, k=key: window.analyze(k, reuse=True),
                           'Abre a configuração da última execução DESTE método (escolha explícita).')
                row.addWidget(r); self.reuse[key] = r
            else:
                lab = QLabel('Não implementada'); lab.setObjectName('BadgeWarn'); row.addWidget(lab)
            row.addStretch()
        lay.addStretch()

    def sync(self):
        p = self.window.project
        self.base.setText('Base que será usada: ' + p.active_base() + ('' if p.ready_for_analysis() else
                          ' — confirme ou reaplique a preparação de compostos antes de analisar.'))
        for k, b in self.reuse.items():
            b.setEnabled(k in p.data['analysis_configs'])


class ResultsPage(QWidget):
    def __init__(self, window):
        super().__init__(); self.window = window
        lay = QVBoxLayout(self)
        lay.addWidget(heading('Resultados', 'Cada execução guarda a revisão do corpus, a seleção efetiva de termos, os parâmetros e o resultado. '
                              'Resultados antigos permanecem como foram calculados, mesmo que o corpus mude.'))
        split = QSplitter(Qt.Vertical); lay.addWidget(split, 1); self.split = split
        top = QWidget(); tl = QVBoxLayout(top); tl.setContentsMargins(0, 0, 0, 0)
        self.list = PagedPanel(window, ['Execução', 'Método', 'Data', 'Revisão', 'Situação', 'Termos', 'Gráfico'], [], 'execucoes',
                               widths={'Execução': 150, 'Método': 170, 'Data': 150, 'Revisão': 150, 'Situação': 260})
        self.list.table.setSelectionMode(QAbstractItemView.SingleSelection)
        tl.addWidget(self.list, 1)
        bar = QHBoxLayout(); tl.addLayout(bar)
        bar.addWidget(button('Abrir gráfico', self.open_chart)); bar.addWidget(button('Recalcular com a base atual', self.recalc,
                                                                                        'Nova execução com a mesma configuração; o resultado antigo é preservado.'))
        bar.addWidget(button('Exportar corpus usado nesta execução', self.export_corpus)); bar.addWidget(button('Ver configuração', self.show_conf))
        self.group_btn = button('Grupo de palavras × modalidades…', self.group_test,
                                'Especificidades: junte palavras num grupo (ex.: direita = bolsonaro, flávio_bolsonaro) e veja, com p, '
                                'em que modalidades o grupo aparece mais ou menos que o esperado.')
        self.word_btn = button('Uma palavra em todas as modalidades…', self.word_test,
                               'Especificidades: a tabela de uma palavra em cada modalidade, significativa ou não (como no IRaMuTeQ).')
        bar.addWidget(self.group_btn); bar.addWidget(self.word_btn); self.group_btn.setEnabled(False); self.word_btn.setEnabled(False)
        bar.addStretch(); split.addWidget(top)
        self.tabs = QTabWidget(); split.addWidget(self.tabs); split.setSizes([300, 450])
        self.list.table.selectionModel().selectionChanged.connect(self.show_selected)

    def sync(self):
        p = self.window.project
        cur = p.current_analysis_fingerprint() if p.ready_for_analysis() and p.data['rows'] else None
        rows = []
        for a in reversed(p.data['analyses']):
            same = cur is not None and a.get('text_fingerprint') == cur
            rows.append({'Execução': a['id'], 'Método': a['method'], 'Data': local_time(a.get('created', a['id'])), 'Revisão': a.get('revision', '—'),
                         'Situação': 'Corresponde à base atual' if same else 'Calculado sobre revisão anterior (preservado)',
                         'Termos': sum(1 for v in a.get('selected', {}).values() if v), 'Gráfico': a.get('chart', '')})
        self.list.model.set_rows(rows)
        if rows:
            self.list.table.selectRow(0)
        else:
            self.tabs.clear()

    def current(self):
        recs = self.list.selected_records()
        if not recs:
            return None
        return next((a for a in self.window.project.data['analyses'] if a['id'] == recs[0]['Execução']), None)

    def show_selected(self, *a):
        an = self.current(); self.tabs.clear()
        spec = bool(an) and an.get('method_key') == 'especificidades'
        self.group_btn.setEnabled(spec); self.word_btn.setEnabled(spec)
        if not an:
            return
        for title, cols, rows in self.window.result_tables(an):
            panel = PagedPanel(self.window, cols, rows, title.lower().replace(' ', '_')); self.tabs.addTab(panel, title)

    def select_analysis(self, aid, tab=None):
        """Seleciona uma execução na lista (e, se pedido, a aba de tabela com esse título)."""
        rows = self.list.model.all if hasattr(self.list.model, 'all') else self.list.model.rows
        for i, r in enumerate(rows):
            if r.get('Execução') == aid:
                self.list.table.selectRow(i); break
        if tab:
            for i in range(self.tabs.count()):
                if self.tabs.tabText(i) == tab:
                    self.tabs.setCurrentIndex(i)

    def _spec_words(self, an, title, label, ask_name):
        from PySide6.QtWidgets import QLineEdit, QCompleter, QFormLayout
        r = an['result']
        if 'counts' not in r:
            QMessageBox.information(self, title, 'Esta execução é de uma versão anterior: use “Recalcular com a base atual” para poder testar '
                                    'palavras e grupos.'); return None
        d = QDialog(self); d.setWindowTitle(title); f = QFormLayout(d)
        name = QLineEdit(); words = QLineEdit(); words.setPlaceholderText('palavras separadas por vírgula')
        comp = QCompleter(sorted(r['counts'])); comp.setCaseSensitivity(Qt.CaseInsensitive); comp.setFilterMode(Qt.MatchContains)
        (words if not ask_name else words).setCompleter(comp)
        if ask_name:
            name.setPlaceholderText('ex.: direita'); f.addRow('Nome do grupo:', name)
        f.addRow(label, words)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); f.addRow(bb)
        fit_window(d, 560, 160)
        if d.exec() != QDialog.Accepted:
            return None
        ws = [w.strip().lower().replace(' ', '_') if w.strip().lower() not in r['counts'] else w.strip().lower() for w in words.text().split(',') if w.strip()]
        return (name.text().strip() or ', '.join(ws[:3])), ws

    def group_test(self):
        an = self.current()
        if not an or an.get('method_key') != 'especificidades':
            return
        got = self._spec_words(an, 'Grupo de palavras × modalidades', 'Palavras do grupo:', True)
        if not got:
            return
        import lexical as L
        name, ws = got
        try:
            rows = L.group_specificities(an['result'], name, ws)
        except ValueError as e:
            QMessageBox.information(self, 'Grupo de palavras', str(e)); return
        missing = [w for w in ws if w not in an['result']['counts']]
        groups = [g for g in an['result'].get('groups', []) if g['Grupo'] != name] + rows
        an['result']['groups'] = groups
        self.window.project.log('Testar grupo de palavras nas especificidades', f"{an['id']}: {name} = {', '.join(ws)}")
        self.window.changed(text=False); self.show_selected(); self.select_analysis(an['id'], 'Grupos de palavras (p)')
        if missing:
            QMessageBox.information(self, 'Grupo de palavras', 'Palavras que não aparecem nesta análise e ficaram de fora: ' + ', '.join(missing))

    def word_test(self):
        an = self.current()
        if not an or an.get('method_key') != 'especificidades':
            return
        got = self._spec_words(an, 'Uma palavra em todas as modalidades', 'Palavra:', False)
        if not got:
            return
        import lexical as L
        _name, ws = got
        rows = [x for w in ws if w in an['result']['counts'] for x in L.spec_table(an['result'], w)]
        if not rows:
            QMessageBox.information(self, 'Especificidades', 'A palavra não aparece entre as formas desta análise.'); return
        d = QDialog(self); d.setWindowTitle('Especificidades de ' + ', '.join(ws)); l = QVBoxLayout(d)
        l.addWidget(PagedPanel(self.window, ['Grupo', 'Modalidade', 'Na_modalidade', 'Total', 'Esperado', 'Percentual', 'Especificidade', 'p', 'Situação'],
                               rows, 'especificidades_da_palavra'))
        fit_window(d, 900, 420); d.exec()

    def open_chart(self):
        an = self.current()
        if an:
            chart = next((c for c in self.window.project.data['charts'] if c.get('analysis') == an['id']), None)
            if chart:
                self.window.editor.load(chart); self.window.go('charts')

    def recalc(self):
        an = self.current()
        if an and self.window.project.ready_for_analysis():
            conf = copy.deepcopy(an['configuration']); conf.setdefault('method', an.get('method_key', 'frequências'))
            self.window.project.log('Recalcular análise', f"a partir da configuração de {an['id']} (escolha explícita)")
            self.window.execute_analysis(conf)
        elif an:
            QMessageBox.information(self, 'Recalcular', 'Prepare ou reaplique os compostos antes.')

    def export_corpus(self):
        an = self.current()
        if an and an.get('revision'):
            rev = self.window.project.revision(an['revision'])
            export_rows(self.window, rev['columns'], rev['rows'], f"corpus_{an['revision']}")

    def show_conf(self):
        an = self.current()
        if an:
            d = QDialog(self); d.setWindowTitle('Configuração da execução'); fit_window(d, 700, 600); l = QVBoxLayout(d)
            info = {k: an.get(k) for k in ('id', 'method', 'created', 'revision', 'text_fingerprint', 'base', 'preparation', 'normalization', 'parameters')}
            info['selecionados'] = sorted(k for k, v in an.get('selected', {}).items() if v)
            t = QPlainTextEdit(json.dumps(info, ensure_ascii=False, indent=2)); t.setReadOnly(True); l.addWidget(t); d.exec()
