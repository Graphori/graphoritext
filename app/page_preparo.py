"""Páginas de preparação: compostos, normalização e verificação do corpus."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox,
                               QMessageBox, QSplitter, QTableWidget, QTableWidgetItem, QFileDialog, QPlainTextEdit,
                               QListWidget, QListWidgetItem, QAbstractItemView)

import engines
import iramuteq
import normalization as N
from core import now, UID
from preparation import normalize_phrase, contexts
from ui_common import heading, card, primary, button, PagedPanel, export_rows, PromptDialog
import notebooklm

COMPOUND_COLUMNS = ['Confirmar', 'Decisão', 'Termo', 'Palavras', 'Ocorrências', 'Textos', 'PMI', 'Dice', 'Origem']


def offer_undo(parent, message, undo):
    """Confirma a importação e oferece desfazê-la na hora."""
    box = QMessageBox(parent); box.setWindowTitle('Importação concluída'); box.setIcon(QMessageBox.Information); box.setText(message)
    ok = box.addButton('OK', QMessageBox.AcceptRole); und = box.addButton('Desfazer esta importação', QMessageBox.DestructiveRole)
    box.setDefaultButton(ok); box.exec()
    if box.clickedButton() is und:
        undo()


def badge(text, kind=''):
    lab = QLabel(text); lab.setObjectName({'ok': 'BadgeOk', 'warn': 'BadgeWarn'}.get(kind, 'Badge')); return lab


class ContextPanel(QWidget):
    """Ocorrências no contexto (texto integral), frequência e distribuição."""

    def __init__(self, window, title='Ocorrências no contexto'):
        super().__init__(); self.window = window; self.job_term = None
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel(title); self.title.setObjectName('H2'); lay.addWidget(self.title)
        self.summary = QLabel('Selecione um item para ver suas ocorrências no texto integral.'); self.summary.setWordWrap(True)
        self.summary.setObjectName('Muted'); lay.addWidget(self.summary)
        self.table = QTableWidget(0, 4); self.table.setHorizontalHeaderLabels(['ID', 'Antes', 'Ocorrência', 'Depois'])
        self.table.verticalHeader().setVisible(False); self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setColumnWidth(0, 70); self.table.setColumnWidth(1, 210); self.table.setColumnWidth(2, 130); self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setWordWrap(False); lay.addWidget(self.table, 1)

    def show_term(self, term, rows_getter):
        if not term:
            return
        self.job_term = term; self.summary.setText(f'Procurando “{term}” em todos os textos…'); self.table.setRowCount(0)
        rows = rows_getter()

        def done(res, term=term):
            if self.job_term != term:
                return
            self.summary.setText(f'“{term}”: {res["total"]} ocorrência(s) em {res["texts"]} texto(s)'
                                 + (f' • mostrando {len(res["hits"])}' if res['total'] > len(res['hits']) else ''))
            self.table.setRowCount(len(res['hits']))
            for i, h in enumerate(res['hits']):
                for j, k in enumerate(['ID', 'Esquerda', 'Ocorrência', 'Direita']):
                    it = QTableWidgetItem(str(h[k]))
                    if k == 'Esquerda':
                        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    self.table.setItem(i, j, it)
        self.window.run_job(lambda progress, cancel: contexts(rows, term, cancel=cancel), done, 'Procurando ocorrências no texto integral', cancellable=True, quiet=True)


class CompoundsPage(QWidget):
    def __init__(self, window):
        super().__init__(); self.window = window; self.rows = []
        lay = QVBoxLayout(self)
        top = QHBoxLayout(); lay.addLayout(top)
        top.addWidget(heading('Compostos', 'Identifique possíveis termos compostos antes de qualquer seleção de palavras. '
                              'A recorrência sugere combinações; só o pesquisador decide se formam unidade de sentido.'), 1)
        self.state = badge('—'); top.addWidget(self.state, 0, Qt.AlignTop)
        c, cl = card(); lay.addWidget(c)
        bar = QHBoxLayout(); cl.addLayout(bar)
        self.minimum = QSpinBox(); self.minimum.setRange(2, 1000000); self.minimum.setValue(3)
        self.maxw = QSpinBox(); self.maxw.setRange(2, 8); self.maxw.setValue(5)
        bar.addWidget(QLabel('Recorrência mínima')); bar.addWidget(self.minimum)
        bar.addWidget(QLabel('Até')); bar.addWidget(self.maxw); bar.addWidget(QLabel('palavras'))
        bar.addWidget(primary('Varrer corpus completo', self.scan)); bar.addStretch()
        bar = QHBoxLayout(); cl.addLayout(bar)
        self.manual = QLineEdit(); self.manual.setPlaceholderText('Termo do pesquisador (ex.: saúde da família) — aceito em qualquer frequência')
        self.manual.returnPressed.connect(self.add)
        bar.addWidget(self.manual, 1); bar.addWidget(button('Adicionar termo', self.add))
        self.status = QLabel(); self.status.setWordWrap(True); self.status.setObjectName('Muted'); cl.addWidget(self.status)
        split = QSplitter(); lay.addWidget(split, 1); self.split = split
        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(0, 0, 0, 0)
        fb = QHBoxLayout(); ll.addLayout(fb)
        self.filter_dec = QComboBox(); self.filter_dec.addItems(['Todas as decisões', 'Pendentes', 'Confirmados', 'Rejeitados', 'Do pesquisador'])
        self.filter_len = QComboBox(); self.filter_len.addItems(['Qualquer tamanho'] + [f'{n} palavras' for n in range(2, 9)])
        fb.addWidget(self.filter_dec); fb.addWidget(self.filter_len); self.fb_widgets = [self.filter_dec, self.filter_len]
        for text, dec in [('Confirmar', 'Confirmado'), ('Rejeitar', 'Rejeitado'), ('Pendente', 'Pendente')]:
            b = button(text, lambda _=False, d=dec: self.decide_selected(d)); fb.addWidget(b); self.fb_widgets.append(b)
        fb.addStretch()
        self.panel = PagedPanel(window, COMPOUND_COLUMNS, [], 'compostos', check_column='Confirmar', editable=('Termo',),
                                on_change=self.on_change, widths={'Confirmar': 74, 'Decisão': 95, 'Termo': 300, 'Origem': 220},
                                importer=self.import_decisions,
                                row_actions=[('Confirmar selecionados', lambda: self.decide_selected('Confirmado')),
                                             ('Rejeitar selecionados', lambda: self.decide_selected('Rejeitado')),
                                             ('Deixar pendentes', lambda: self.decide_selected('Pendente'))])
        ll.addWidget(self.panel, 1)
        self.panel.table.selectionModel().selectionChanged.connect(self.selected)
        self.filter_dec.currentIndexChanged.connect(self.apply_filter); self.filter_len.currentIndexChanged.connect(self.apply_filter)
        split.addWidget(left)
        self.ctx = ContextPanel(window); split.addWidget(self.ctx); split.setSizes([820, 480])
        left.setMinimumWidth(430); self.ctx.setMinimumWidth(240)
        foot = QHBoxLayout(); lay.addLayout(foot)
        self.prepare_btn = primary('Confirmar e preparar corpus', self.prepare); foot.addWidget(self.prepare_btn)
        foot.addWidget(button('Corpus já preparado…', self.declare_prepared, 'Para material cujos compostos já foram unidos por sublinhado: preserva o texto sem transformá-lo de novo.'))
        foot.addStretch()
        foot.addWidget(button('Exportar corpus', self.export_corpus, 'Exporta o corpus preparado (texto integral)'))
        foot.addWidget(button('Exportar aplicações', self.export_replacements, 'Tabela de aplicação dos compostos (ocorrências e textos)'))

    # ------------------------------------------------------------ dados
    def comp(self):
        return self.window.project.data['compounds']

    def build_rows(self):
        c = self.comp(); review = c['review']; rows = []; seen = set()
        for term, occ, texts, pmi, dice in c['candidates']:
            rv = review.get(term, {}); seen.add(term)
            rows.append({'Confirmar': rv.get('Decisão') == 'Confirmado', 'Decisão': rv.get('Decisão', 'Pendente'), 'Termo': term,
                         'Palavras': len(term.split()), 'Ocorrências': occ, 'Textos': texts, 'PMI': pmi, 'Dice': dice,
                         'Origem': rv.get('Origem') or 'Sugestão por recorrência'})
        manual = [(t, rv) for t, rv in review.items() if t not in seen]
        for term, rv in manual:
            rows.append({'Confirmar': rv.get('Decisão') == 'Confirmado', 'Decisão': rv.get('Decisão', 'Pendente'), 'Termo': term,
                         'Palavras': len(term.split()), 'Ocorrências': rv.get('Ocorrências', ''), 'Textos': rv.get('Textos', ''),
                         'PMI': None, 'Dice': None, 'Origem': rv.get('Origem', 'Definido pelo pesquisador')})
        return rows

    def sync(self):
        p = self.window.project
        self.rows = self.build_rows(); self.panel.model.set_rows(self.rows); self.apply_filter()
        st, det = p.preparation_state()
        self.state.setText('Preparação ' + st); self.state.setObjectName({'válida': 'BadgeOk', 'desatualizada': 'BadgeWarn'}.get(st, 'Badge'))
        self.state.style().unpolish(self.state); self.state.style().polish(self.state)
        scan = self.comp()['scan']
        msg = 'Varredura pendente. Você pode adicionar seus termos antes ou depois.'
        if scan:
            from core import local_time
            msg = (f"{scan['texts_scanned']} textos examinados integralmente em {local_time(scan.get('when', ''))}; {scan['total_candidates']:,} combinações "
                   f"com recorrência ≥ {scan['min_frequency']} ({2}–{scan['max_words']} palavras), todas acessíveis por página e busca.").replace(',', '.')
        conf = sum(1 for r in self.rows if r['Decisão'] == 'Confirmado')
        self.status.setText(msg + f' • {conf} confirmado(s). {det}')
        self.prepare_btn.setText('Reaplicar compostos confirmados' if st == 'desatualizada' else 'Confirmar e preparar corpus')

    def apply_filter(self):
        d = self.filter_dec.currentIndex(); n = self.filter_len.currentIndex()

        def pred(r):
            if d == 1 and r['Decisão'] != 'Pendente': return False
            if d == 2 and r['Decisão'] != 'Confirmado': return False
            if d == 3 and r['Decisão'] != 'Rejeitado': return False
            if d == 4 and 'pesquisador' not in r['Origem'] and 'Editado' not in r['Origem']: return False
            if n and r['Palavras'] != n + 1: return False
            return True
        self.panel.model.set_filter(predicate=pred)

    def set_decision(self, term, decision, origin=None):
        review = self.comp()['review']; rv = review.setdefault(term, {})
        rv['Decisão'] = decision
        if origin:
            rv['Origem'] = origin
        self.window.project.log('Revisar composto', f'{term}: {decision}')

    def on_change(self, record, column, new, old):
        if not self.window.edit_allowed():
            return False
        if column == 'Confirmar':
            dec = 'Confirmado' if new else 'Pendente'
            self.set_decision(record['Termo'], dec); record['Decisão'] = dec
            self.window.changed(text=False); return True
        if column == 'Termo':
            try:
                phrase = normalize_phrase(new)
            except ValueError as e:
                QMessageBox.information(self, 'Editar proposta', str(e)); return False
            if phrase == record['Termo']:
                return False
            self.set_decision(record['Termo'], 'Rejeitado', None)
            self.comp()['review'].setdefault(record['Termo'], {})['Nota'] = f'Substituído pela edição: {phrase}'
            self.set_decision(phrase, 'Confirmado', f"Editado de: {record['Termo']}")
            self.window.changed(text=False); self.sync(); self.count_manual(phrase); return False
        return True

    def decide_selected(self, decision):
        recs = self.panel.selected_records()
        if not recs or not self.window.edit_allowed():
            return
        for r in recs:
            self.set_decision(r['Termo'], decision); r['Decisão'] = decision; r['Confirmar'] = decision == 'Confirmado'
        self.panel.model.refresh_page(); self.window.changed(text=False); self.sync()

    def selected(self, *a):
        recs = self.panel.selected_records()
        if recs:
            self.ctx.show_term(recs[-1]['Termo'], lambda: self.window.project.data['rows'])

    # ---------------------------------------------------------- ações
    def add(self):
        if not self.window.edit_allowed():
            return
        try:
            phrase = normalize_phrase(self.manual.text())
        except ValueError as e:
            QMessageBox.information(self, 'Termo composto', str(e)); return
        rv = self.comp()['review'].get(phrase, {})
        self.set_decision(phrase, 'Confirmado', rv.get('Origem') or 'Definido pelo pesquisador')
        self.manual.clear(); self.window.changed(text=False); self.sync(); self.count_manual(phrase)

    def import_decisions(self):
        """Traz de volta a lista de compostos exportada e editada fora do programa."""
        import copy
        import table_import as TI
        w = self.window
        if not w.edit_allowed() or not w.project.data['rows']:
            return
        path = TI.choose_file(self, 'Importar decisões sobre compostos')
        if not path:
            return
        got = TI.read_or_warn(self, path, [('Termo', 'Composto', 'Expressão', 'Termo composto')])
        if not got:
            return
        cols, rows = got
        c_term = TI.find_col(cols, 'Termo', 'Composto', 'Expressão', 'Termo composto')
        c_dec = TI.find_col(cols, 'Decisão', 'Decisao', 'Status', 'Situação')
        c_conf = TI.find_col(cols, 'Confirmar', 'Confirmado', 'Unir', 'Usar')
        if not c_dec and not c_conf:
            QMessageBox.warning(self, 'Importar compostos', 'A planilha precisa da coluna “Decisão” (Confirmado, Rejeitado ou Pendente) '
                                'ou da coluna “Confirmar” (Sim/Não).'); return
        current = {r['Termo']: r['Decisão'] for r in self.rows}
        for t, rv in self.comp()['review'].items():
            current.setdefault(t, rv.get('Decisão', 'Pendente'))
        plan = {}; changes = []; problems = []
        for i, r in enumerate(rows, 2):
            raw = r.get(c_term, '').strip()
            if not raw:
                continue
            try:
                term = normalize_phrase(raw.replace('_', ' '))
            except ValueError as e:
                problems.append(dict(Linha=i, Item=raw, Situação=f'Termo inválido: {e}')); continue
            d_dec = None
            if c_dec and r.get(c_dec, '').strip():
                d_dec = TI.parse_choice(r[c_dec], TI.COMPOUND_DECISIONS)
                if d_dec is None:
                    problems.append(dict(Linha=i, Item=term, Situação=f'Decisão não reconhecida: “{r[c_dec]}”. Use Confirmado, Rejeitado ou Pendente.')); continue
            d_conf = TI.parse_bool(r.get(c_conf, '')) if c_conf else None
            if c_conf and r.get(c_conf, '').strip() and d_conf is None:
                problems.append(dict(Linha=i, Item=term, Situação=f'Valor de “Confirmar” não reconhecido: “{r[c_conf]}”. Use Sim ou Não.')); continue
            cur = current.get(term)
            if d_dec and d_dec != cur:
                dec = d_dec
            elif d_conf is not None and cur is not None and d_conf != (cur == 'Confirmado'):
                dec = 'Confirmado' if d_conf else 'Pendente'
            elif cur is None:
                dec = d_dec or ('Confirmado' if d_conf else 'Pendente')
            else:
                continue
            if term in plan and plan[term] != dec:
                problems.append(dict(Linha=i, Item=term, Situação=f'O termo aparece mais de uma vez com decisões diferentes ({plan[term]} e {dec}); '
                                     'valeu a primeira.')); continue
            if dec == cur:
                continue
            plan[term] = dec
            changes.append(dict(Linha=i, Item=term, Campo='Decisão' if cur is not None else 'Novo termo do pesquisador',
                                Antes=cur or '—', Depois=dec))
        if not TI.preview(self, 'Importar decisões sobre compostos', f'Arquivo: <b>{Path(path).name}</b>', changes, problems):
            return
        snapshot = copy.deepcopy(self.comp()['review'])
        new_terms = [t for t in plan if t not in current]
        for term, dec in plan.items():
            self.set_decision(term, dec, 'Definido pelo pesquisador (planilha importada)' if term in new_terms else None)
        w.project.log('Importar decisões de compostos', f'{Path(path).name}: {len(plan)} alteração(ões), {len(new_terms)} termo(s) novo(s), '
                      f'{len(problems)} linha(s) não aplicada(s)')
        w.changed(text=False); self.sync()
        for t in new_terms:
            self.count_manual(t)

        def undo():
            self.comp()['review'].clear(); self.comp()['review'].update(snapshot)
            w.project.log('Desfazer importação de compostos', Path(path).name); w.changed(text=False); self.sync()
        offer_undo(self, f'{len(plan)} decisão(ões) importada(s) de {Path(path).name}.', undo)

    def count_manual(self, phrase):
        rows = self.window.project.data['rows']; project = self.window.project

        def done(res):
            if self.window.project is project:
                rv = project.data['compounds']['review'].get(phrase)
                if rv is not None:
                    rv['Ocorrências'] = res['total']; rv['Textos'] = res['texts']; self.sync()
        self.window.run_job(lambda progress, cancel: contexts(rows, phrase, limit=0, cancel=cancel), done, f'Contando “{phrase}” no texto integral', cancellable=True, quiet=True)

    def scan(self):
        w = self.window
        if not w.edit_allowed() or not w.project.data['rows']:
            return
        p = w.project; minimum = self.minimum.value(); maxw = self.maxw.value(); rows = p.data['rows']
        w.busy = True

        def done(result):
            w.busy = False
            p.data['compounds']['candidates'] = [[r['Termo'], r['Ocorrências'], r['Textos'], r['PMI'], r['Dice']] for r in result['candidates']]
            p.data['compounds']['scan'] = {k: v for k, v in result.items() if k != 'candidates'}
            p.data['compounds']['scan']['when'] = now()
            p.data['compounds']['scan']['input_fingerprint'] = p.text_fingerprint()
            p.log('Varredura de compostos', f"{len(rows)} textos; recorrência ≥ {minimum}; 2–{maxw} palavras; {result['total_candidates']} candidatos; decisões anteriores preservadas")
            w.changed(text=False); self.sync()
        w.run_engine('preparation', 'scan_compounds', (rows, minimum, maxw), done, 'Identificando compostos em todos os textos',
                     lambda: setattr(w, 'busy', False), size=engines.text_size(rows))

    def prepare(self):
        w = self.window; p = w.project
        if not w.edit_allowed() or not p.data['rows']:
            return
        terms = sorted(t for t, rv in p.data['compounds']['review'].items() if rv.get('Decisão') == 'Confirmado')
        if p.data['compounds']['scan'] is None and not terms:
            QMessageBox.information(self, 'Preparação', 'Faça a varredura ou adicione termos e revise-os antes de confirmar. '
                                    'Se o corpus já está preparado, use “Corpus já preparado…”.'); return
        p.ensure_uids(); rows = [dict(r) for r in p.data['rows']]; hashes = p.row_hashes(); w.busy = True

        def done(result):
            w.busy = False
            rid = p.record_preparation(result['rows'], terms, result['method'], result['replacements'], hashes)
            for r in result['replacements']:
                rv = p.data['compounds']['review'].get(r['Termo'])
                if rv is not None:
                    rv['Ocorrências'] = r['Ocorrências']; rv['Textos'] = r['Textos']
            p.log('Preparar corpus (compostos)', result['method'] + f'; revisão {rid}; termos: ' + (', '.join(terms) or 'nenhum'))
            p.decide('Revisão de compostos confirmada', f'{len(terms)} termo(s) confirmados pelo pesquisador aplicados na revisão {rid}; texto original preservado.', 'Registro automático')
            w.changed(text=True); self.sync(); w.refresh_status()
        w.run_engine('preparation', 'apply_compounds', (rows, terms), done, 'Aplicando compostos no corpus completo',
                     lambda: setattr(w, 'busy', False), size=engines.text_size(rows))

    def declare_prepared(self, ask=True):
        from preparation import existing_compounds
        w = self.window; p = w.project
        if not w.edit_allowed() or not p.data['rows']:
            return
        top, total = existing_compounds(p.data['rows'], 2000)
        msg = (f'Declarar que este corpus já foi preparado?\n\n{total} ocorrência(s) de {len(top)} forma(s) com sublinhado foram encontradas'
               + (f' (ex.: {", ".join(t for t, _ in top[:6])}).' if top else '.') +
               '\n\nO texto será usado como está: nenhuma transformação de compostos será repetida. '
               'Você ainda pode adicionar novos compostos depois e reaplicar.')
        if ask and QMessageBox.question(self, 'Corpus já preparado', msg) != QMessageBox.Yes:
            return
        p.ensure_uids()
        terms = [t.replace('_', ' ') for t, _ in top]
        for t in terms:
            try:
                ph = normalize_phrase(t)
            except ValueError:
                continue
            p.data['compounds']['review'].setdefault(ph, dict(Decisão='Confirmado', Origem='Já unido no material importado'))
        rid = p.record_preparation(p.data['rows'], terms,
                                   'Declarado pelo pesquisador: corpus já preparado; compostos existentes preservados; nenhuma transformação aplicada',
                                   [dict(Termo=t.replace('_', ' '), Forma=t, Ocorrências=n, Textos='') for t, n in top],
                                   p.row_hashes(), declared=True, label='Corpus declarado como já preparado')
        p.data['material']['declared_prepared'] = True
        p.log('Declarar corpus preparado', f'{len(top)} formas com sublinhado preservadas; revisão {rid}')
        p.decide('Corpus declarado como já preparado', 'Declaração do pesquisador registrada; nenhuma transformação aplicada.', 'Registro automático')
        w.changed(text=True); self.sync(); w.refresh_status()

    def export_corpus(self):
        p = self.window.project
        if p.preparation_state()[0] != 'válida':
            QMessageBox.information(self, 'Exportar', 'Prepare (ou reaplique) os compostos primeiro.'); return
        export_rows(self.window, p.data['columns'], p.effective_rows(), 'corpus_preparado')

    def export_replacements(self):
        prep = self.window.project.data.get('preparation')
        if prep:
            export_rows(self.window, ['Termo', 'Forma', 'Ocorrências', 'Textos'], prep['replacements'], 'aplicacao_compostos')


class NormalizationPage(QWidget):
    def __init__(self, window):
        super().__init__(); self.window = window
        lay = QVBoxLayout(self)
        top = QHBoxLayout(); lay.addLayout(top)
        top.addWidget(heading('Erros de redação e variantes', 'Depois dos compostos e antes das stopwords: o programa indica possíveis erros '
                              'de redação/digitação, aglutinações e variantes (gráficas, de acento, de número e de gênero, conforme o idioma). '
                              'A indicação é obrigatória; aplicar cada sugestão é decisão sua. Nada é excluído aqui.'), 1)
        self.state = badge('—'); top.addWidget(self.state, 0, Qt.AlignTop)
        c, cl = card(); lay.addWidget(c); bar = QHBoxLayout(); cl.addLayout(bar)
        self.params = {}
        for key, label, tip, lo, hi, val in [('min_freq_correta', 'Forma correta ≥', 'Frequência mínima da forma considerada correta', 1, 10**6, 5),
                                             ('max_freq_erro', 'Possível erro ≤', 'Frequência máxima de uma forma tratada como possível erro', 1, 10**6, 2),
                                             ('max_freq_raro', 'Termo raro ≤', 'Frequência máxima de termo raro', 0, 10**6, 2)]:
            s = QSpinBox(); s.setRange(lo, hi); s.setValue(val); s.setToolTip(tip); self.params[key] = s
            lab = QLabel(label); lab.setToolTip(tip); bar.addWidget(lab); bar.addWidget(s)
            if key == 'max_freq_erro':
                bar.addStretch(); bar = QHBoxLayout(); cl.addLayout(bar)
        self.sim = QDoubleSpinBox(); self.sim.setRange(0.5, 1.0); self.sim.setSingleStep(0.01); self.sim.setValue(0.85)
        bar.addWidget(QLabel('Similaridade ≥')); bar.addWidget(self.sim); bar.addStretch()
        nb = QHBoxLayout(); cl.addLayout(nb)
        bar.insertWidget(bar.count() - 1, primary('Detectar sugestões', self.detect))
        nb.addWidget(QLabel('NotebookLM (opcional):'))
        nb.addWidget(button('Exportar TXT filtrado', self.export_nb))
        nb.addWidget(button('Ver prompt', lambda: PromptDialog(self, 'Triagem de sugestões — NotebookLM', notebooklm.AVISO_IA +
                                                                '\n\nExporte o TXT, envie-o você mesmo ao NotebookLM com este prompt e importe o retorno. '
                                                                'O retorno apenas anota as sugestões; as decisões continuam suas.', notebooklm.PROMPT_TRIAGEM).exec()))
        nb.addWidget(button('Importar triagem', self.import_nb)); nb.addStretch()
        self.status = QLabel(); self.status.setObjectName('Muted'); self.status.setWordWrap(True); cl.addWidget(self.status)
        split = QSplitter(); lay.addWidget(split, 1); self.split = split
        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(0, 0, 0, 0)
        fb = QHBoxLayout(); ll.addLayout(fb)
        self.cat = QComboBox(); self.cat.addItems(['Erros e variantes prováveis (sem termos raros)', 'Todas as categorias'] + N.CATEGORIES)
        self.dec = QComboBox(); self.dec.addItems(['Todas as decisões', 'Pendente', 'Aplicar', 'Manter'])
        self.tri = QComboBox(); self.tri.addItems(['Qualquer triagem', 'Triagem: manter', 'Triagem: descartar', 'Sem triagem'])
        self.fb_widgets = []
        for cb in (self.cat, self.dec, self.tri):
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setMinimumContentsLength(15); cb.setToolTip('Filtro')
            fb.addWidget(cb); cb.currentIndexChanged.connect(self.apply_filter); self.fb_widgets.append(cb)
        for text, d in [('Aplicar', 'Aplicar'), ('Manter', 'Manter'), ('Pendente', 'Pendente')]:
            b = button(text, lambda _=False, d=d: self.decide(d)); fb.addWidget(b); self.fb_widgets.append(b)
        fb.addStretch()
        self.panel = PagedPanel(window, N.COLUMNS, [], 'sugestoes_normalizacao', editable=('Destino final', 'Justificativa'),
                                on_change=self.on_change, widths={'ID': 100, 'Decisão': 80, 'Categoria': 190, 'Forma': 150, 'Destino sugerido': 150,
                                                                  'Destino final': 130, 'Evidência': 300, 'Triagem externa': 200},
                                importer=self.import_decisions,
                                row_actions=[('Aplicar nas selecionadas', lambda: self.decide('Aplicar')),
                                             ('Manter as selecionadas', lambda: self.decide('Manter')),
                                             ('Deixar pendentes', lambda: self.decide('Pendente'))])
        ll.addWidget(self.panel, 1); split.addWidget(left)
        self.ctx = ContextPanel(window); split.addWidget(self.ctx); split.setSizes([900, 420])
        left.setMinimumWidth(430); self.ctx.setMinimumWidth(240)
        self.panel.table.selectionModel().selectionChanged.connect(self.selected)
        foot = QHBoxLayout(); lay.addLayout(foot)
        self.apply_btn = primary('Validar e aplicar regras', self.apply); foot.addWidget(self.apply_btn)
        foot.addWidget(button('Desativar normalização', self.disable, 'A revisão normalizada é preservada no histórico; as análises voltam a usar o corpus preparado.'))
        foot.addStretch(); foot.addWidget(button('Exportar regras', self.export_rules))

    def norm(self):
        return self.window.project.data['normalization']

    def sync(self):
        p = self.window.project
        self.panel.model.set_rows(self.norm()['suggestions']); self.apply_filter()
        st, det = p.normalization_state()
        self.state.setText('Normalização ' + st); self.state.setObjectName({'válida': 'BadgeOk', 'desatualizada': 'BadgeWarn'}.get(st, 'Badge'))
        self.state.style().unpolish(self.state); self.state.style().polish(self.state)
        sug = self.norm()['suggestions']
        counts = {d: sum(1 for s in sug if s['Decisão'] == d) for d in N.DECISIONS}
        raros = sum(1 for s in sug if s['Categoria'] == 'Termo raro')
        self.status.setText(f'{len(sug) - raros:,} possível(is) erro(s) ou variante(s) e {raros:,} termo(s) raro(s) (estes ficam fora da lista inicial; '
                            f'veja-os no filtro). {counts["Aplicar"]} marcada(s) para aplicar. {det}'.replace(',', '.'))

    def apply_filter(self):
        c = self.cat.currentIndex(); d = self.dec.currentIndex(); t = self.tri.currentIndex()

        def pred(s):
            if c == 0 and s['Categoria'] == 'Termo raro': return False
            if c >= 2 and s['Categoria'] != N.CATEGORIES[c - 2]: return False
            if d and s['Decisão'] != ['', 'Pendente', 'Aplicar', 'Manter'][d]: return False
            tri = s.get('Triagem externa', '')
            if t == 1 and not tri.startswith('Manter'): return False
            if t == 2 and not tri.startswith('Descartar'): return False
            if t == 3 and tri: return False
            return True
        self.panel.model.set_filter(predicate=pred)

    def on_change(self, rec, col, new, old):
        if not self.window.edit_allowed():
            return False
        self.window.project.log('Editar sugestão de normalização', f"{rec['ID']} {rec['Forma']}: {col} = {new}")
        self.window.changed(text=False); return True

    def import_decisions(self):
        """Traz de volta as sugestões exportadas e editadas fora (Decisão, Destino final, Justificativa)."""
        import copy
        import table_import as TI
        w = self.window
        sugs = self.norm()['suggestions']
        if not w.edit_allowed():
            return
        if not sugs:
            QMessageBox.information(self, 'Importar sugestões', 'Clique em Detectar sugestões antes de importar decisões.'); return
        path = TI.choose_file(self, 'Importar decisões sobre erros e variantes')
        if not path:
            return
        got = TI.read_or_warn(self, path, [('Forma', 'ID', 'Palavra')])
        if not got:
            return
        cols, rows = got
        c_id = TI.find_col(cols, 'ID', 'Código'); c_form = TI.find_col(cols, 'Forma', 'Palavra')
        fields = [(TI.find_col(cols, 'Decisão', 'Decisao', 'Status'), 'Decisão'), (TI.find_col(cols, 'Destino final', 'Destino', 'Correção', 'Correcao'), 'Destino final'),
                  (TI.find_col(cols, 'Justificativa', 'Motivo', 'Observação', 'Observacao'), 'Justificativa')]
        fields = [(c, f) for c, f in fields if c]
        if not fields:
            QMessageBox.warning(self, 'Importar sugestões', 'A planilha precisa de ao menos uma destas colunas: Decisão, Destino final ou Justificativa.'); return
        by_id = {s['ID']: s for s in sugs}; by_form = {}
        for s in sugs:
            by_form.setdefault(s['Forma'].lower(), s)
        plan = []; changes = []; problems = []
        for i, r in enumerate(rows, 2):
            s = by_id.get(r.get(c_id, '').strip()) if c_id else None
            if s is None and c_form:
                s = by_form.get(r.get(c_form, '').strip().lower())
            item = r.get(c_form, '') if c_form else r.get(c_id, '')
            if not item.strip():
                continue
            if s is None:
                problems.append(dict(Linha=i, Item=item, Situação='Sugestão não encontrada na lista atual (talvez a detecção tenha sido refeita '
                                     'com outros parâmetros). Nada foi alterado para esta linha.')); continue
            for col, field in fields:
                val = r.get(col, '').strip()
                if field == 'Decisão':
                    if not val and s.get('Decisão', 'Pendente') == 'Pendente':
                        continue
                    new = TI.parse_choice(val, TI.NORM_DECISIONS)
                    if new is None:
                        problems.append(dict(Linha=i, Item=s['Forma'], Situação=f'Decisão não reconhecida: “{val}”. Use Aplicar, Manter ou Pendente.')); continue
                else:
                    new = val
                if str(s.get(field, '') or '') != new:
                    plan.append((s, field, new))
                    changes.append(dict(Linha=i, Item=f"{s['Forma']} ({s['Categoria']})", Campo=field, Antes=s.get(field, '') or '—', Depois=new or '—'))
        if not TI.preview(self, 'Importar decisões sobre erros e variantes', f'Arquivo: <b>{Path(path).name}</b>', changes, problems):
            return
        snapshot = copy.deepcopy(sugs)
        for s, field, new in plan:
            s[field] = new
        w.project.log('Importar decisões de erros e variantes', f'{Path(path).name}: {len(plan)} alteração(ões), {len(problems)} linha(s) não aplicada(s)')
        w.changed(text=False); self.sync()

        def undo():
            self.norm()['suggestions'] = snapshot
            w.project.log('Desfazer importação de erros e variantes', Path(path).name); w.changed(text=False); self.sync()
        offer_undo(self, f'{len(plan)} alteração(ões) importada(s) de {Path(path).name}. Para valerem no corpus, clique em Validar e aplicar regras.', undo)

    def decide(self, d):
        recs = self.panel.selected_records()
        if not recs or not self.window.edit_allowed():
            return
        for r in recs:
            r['Decisão'] = d
        self.window.project.log('Decidir sugestões de normalização', f'{len(recs)} → {d}')
        self.panel.model.refresh_page(); self.window.changed(text=False); self.sync()

    def selected(self, *a):
        recs = self.panel.selected_records()
        if recs:
            self.ctx.show_term(recs[-1]['Forma'], self.base_rows)

    def base_rows(self):
        p = self.window.project
        return p.revision_rows(p.data['preparation']['revision']) if p.data.get('preparation') else p.data['rows']

    def detect(self):
        w = self.window; p = w.project
        if not w.edit_allowed() or not p.data['rows']:
            return
        if p.preparation_state()[0] != 'válida':
            QMessageBox.information(self, 'Erros e variantes', 'Confirme a preparação de compostos antes: a normalização opera sobre o corpus preparado, '
                                    'para que preposições internas de compostos não sejam afetadas.'); return
        if not w.ensure_language():
            return
        params = {k: s.value() for k, s in self.params.items()}; params['min_sim_erro'] = self.sim.value(); params['language'] = p.data['language']
        rows = self.base_rows(); old = list(self.norm()['suggestions']); w.busy = True

        def done(res):
            w.busy = False
            self.norm()['suggestions'] = N.merge_previous(res, old); self.norm()['params'] = params
            self.norm()['scan_fp'] = p.data['preparation']['revision']
            p.log('Indicar possíveis erros de redação e variantes', f'{len(res)} sugestões; idioma {params["language"]}; parâmetros {params}; decisões anteriores preservadas por ID')
            w.changed(text=False); self.sync()
        w.run_engine('normalization', 'detect', (rows, params), done, 'Indicando possíveis erros de redação e variantes',
                     lambda: setattr(w, 'busy', False), size=engines.text_size(rows))

    def apply(self):
        w = self.window; p = w.project
        if not w.edit_allowed():
            return
        if p.preparation_state()[0] != 'válida':
            QMessageBox.information(self, 'Erros e variantes', 'A preparação de compostos precisa estar válida.'); return
        rules, errors = N.validate_rules(self.norm()['suggestions'])
        if errors:
            QMessageBox.warning(self, 'Regras inconsistentes', 'Nada foi aplicado. Corrija:\n\n' + '\n'.join(errors[:25])); return
        if not rules:
            QMessageBox.information(self, 'Erros e variantes', 'Nenhuma sugestão marcada como “Aplicar”.'); return
        prep_rid = p.data['preparation']['revision']; rows = p.revision_rows(prep_rid); w.busy = True

        def done(res):
            w.busy = False
            rid = p.record_normalization(res['rows'], res['rules'], res['method'])
            p.log('Aplicar normalização', f'{len(rules)} regras; revisão {rid} a partir de {prep_rid}; {res["method"]}')
            p.decide('Normalização aplicada', f'{len(rules)} regra(s) aceitas pelo pesquisador; revisão {rid}.', 'Registro automático')
            w.changed(text=True); self.sync(); w.refresh_status()
        w.run_engine('normalization', 'apply_rules', (rows, rules), done, 'Aplicando normalização',
                     lambda: setattr(w, 'busy', False), size=engines.text_size(rows))

    def disable(self):
        p = self.window.project
        if self.norm().get('applied') and self.window.edit_allowed():
            p.log('Desativar normalização', f"revisão {self.norm()['applied']['revision']} preservada no histórico")
            self.norm()['applied'] = None; self.window.changed(text=True); self.sync(); self.window.refresh_status()

    def export_rules(self):
        a = self.norm().get('applied')
        if a:
            export_rows(self.window, ['ID', 'Forma', 'Destino', 'Categoria', 'Ocorrências', 'Textos'], a['rules'], 'regras_normalizacao')

    def export_nb(self):
        recs = self.panel.model.visible_records()
        if not recs:
            return
        if QMessageBox.question(self, 'Privacidade', notebooklm.AVISO_IA + f'\n\nO TXT conterá {len(recs)} sugestão(ões) e trechos do corpus. Continuar?') != QMessageBox.Yes:
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Salvar TXT para o NotebookLM', 'sugestoes_GraphoriText_para_NotebookLM.txt', 'TXT (*.txt)')
        if path:
            rows = self.base_rows()
            self.window.run_job(lambda progress: notebooklm.export_suggestions(path, recs, rows),
                                lambda _: self.window.project.log('Exportar sugestões para NotebookLM', f'{len(recs)} sugestões; arquivo local {Path(path).name}'),
                                'Gerando TXT com contextos')

    def import_nb(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Importar triagem do NotebookLM', '', 'TXT (*.txt)')
        if not path:
            return
        try:
            res = notebooklm.import_filter(path, self.norm()['suggestions'])
        except Exception as e:
            QMessageBox.warning(self, 'Triagem', str(e)); return
        self.window.project.log('Importar triagem NotebookLM', f"{res['read']} lidas; {res['keep']} manter; {res['discard']} descartar; decisões não alteradas")
        self.window.changed(text=False); self.sync()
        QMessageBox.information(self, 'Triagem', f"{res['read']} sugestões anotadas ({res['keep']} manter, {res['discard']} descartar). "
                                f"{res['not_returned']} não vieram no retorno. Todas as decisões continuam com você.")


class VerifyPage(QWidget):
    def __init__(self, window):
        super().__init__(); self.window = window; self.issues = []
        lay = QVBoxLayout(self)
        lay.addWidget(heading('Verificar corpus e exportar para o IRaMuTeQ',
                              'Confere IDs, textos, variáveis e compatibilidade do formato. A exportação é bloqueada enquanto houver problemas graves. '
                              'Compatibilidade de formato não significa equivalência estatística.'))
        c, cl = card(); lay.addWidget(c)
        row = QHBoxLayout(); cl.addLayout(row)
        self.base = QComboBox(); self.base.addItems(['Corpus ativo das análises (preparado/normalizado)', 'Base de trabalho (texto atual)', 'Origem importada (sem alterações)'])
        row.addWidget(QLabel('Base:')); row.addWidget(self.base, 1)
        row = QHBoxLayout(); cl.addLayout(row)
        row.addWidget(primary('Verificar', self.verify)); row.addWidget(button('Exportar corpus IRaMuTeQ (.txt)', self.export_iramuteq))
        row.addWidget(button('Exportar base integrada', self.export_integrated, 'ID | variáveis | texto original | texto preparado')); row.addStretch()
        vr = QHBoxLayout(); cl.addLayout(vr)
        vr.addWidget(QLabel('Variáveis no cabeçalho:'))
        self.vars = QListWidget(); self.vars.setMaximumHeight(90); self.vars.setMinimumHeight(36); self.vars.setFlow(QListWidget.LeftToRight); self.vars.setWrapping(True)
        vr.addWidget(self.vars, 1)
        self.preview = QPlainTextEdit(); self.preview.setReadOnly(True); self.preview.setMaximumHeight(110); self.preview.setMinimumHeight(44); cl.addWidget(self.preview)
        self.panel = PagedPanel(window, ['Gravidade', 'Item', 'ID', 'Detalhe'], [], 'verificacao_corpus', widths={'Item': 230, 'ID': 160, 'Detalhe': 420})
        lay.addWidget(self.panel, 1)

    def sync(self):
        p = self.window.project; checked = {self.vars.item(i).text(): self.vars.item(i).checkState() for i in range(self.vars.count())}
        self.vars.clear()
        for v in p.variables():
            it = QListWidgetItem(v); it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            default = Qt.Unchecked if v in ('Arquivo', 'Extração') else Qt.Checked
            it.setCheckState(checked.get(v, default)); self.vars.addItem(it)

    def chosen_vars(self):
        return [self.vars.item(i).text() for i in range(self.vars.count()) if self.vars.item(i).checkState() == Qt.Checked]

    def rows(self):
        p = self.window.project; i = self.base.currentIndex()
        if i == 0:
            if not p.ready_for_analysis():
                QMessageBox.information(self, 'Base', 'A preparação está pendente ou desatualizada; usando a base de trabalho.')
            return p.effective_rows()
        if i == 1:
            return p.data['rows']
        src = p.data.get('source')
        return p.revision_rows(src['revision']) if src else p.data['rows']

    def verify(self):
        p = self.window.project; rows = self.rows(); vars_ = self.chosen_vars()
        self.issues = iramuteq.check(rows, p.data['columns'], vars_)
        self.panel.model.set_rows(self.issues)
        bad = iramuteq.blocking(self.issues)
        self.preview.setPlainText('\n'.join(iramuteq.header(r, vars_) for r in rows[:5]) +
                                  f'\n\n{len(bad)} problema(s) que bloqueiam a exportação; {len(self.issues) - len(bad)} aviso(s).')
        p.log('Verificar corpus', f'{len(rows)} textos; {len(bad)} bloqueios; {len(self.issues) - len(bad)} avisos')
        return not bad

    def export_iramuteq(self):
        p = self.window.project
        if not self.verify():
            QMessageBox.warning(self, 'Exportação bloqueada', 'Corrija os problemas marcados como “Bloqueia” na tabela.'); return
        path, _ = QFileDialog.getSaveFileName(self, 'Exportar corpus IRaMuTeQ', 'corpus_iramuteq.txt', 'TXT UTF-8 (*.txt)')
        if not path:
            return
        rows = [dict(r) for r in self.rows()]; vars_ = self.chosen_vars(); cols = p.data['columns']

        def work(progress):
            from core import export_table
            out, mapping = iramuteq.export(path, rows, cols, vars_)
            export_table(Path(path).with_name(Path(path).stem + '_correspondencia_ids.csv'), ['ID original', 'ID IRaMuTeQ', 'Cabeçalho'], mapping)
            return out

        def done(out):
            p.log('Exportar corpus IRaMuTeQ', f'{Path(out).name}; {len(rows)} textos; base: {self.base.currentText()}; variáveis: {", ".join(vars_) or "nenhuma"}')
            self.window.statusBar().showMessage(f'Corpus IRaMuTeQ exportado com tabela de correspondência de IDs: {out}')
        self.window.run_job(work, done, 'Exportando corpus IRaMuTeQ')

    def export_integrated(self):
        p = self.window.project
        eff = {r.get(UID): r.get('Texto', '') for r in p.effective_rows()}
        rows = [dict({c: r.get(c, '') for c in p.data['columns'] if c != 'Texto'}, **{'Texto original': r.get('Texto', ''), 'Texto preparado': eff.get(r.get(UID), '')})
                for r in p.data['rows']]
        export_rows(self.window, [c for c in p.data['columns'] if c != 'Texto'] + ['Texto original', 'Texto preparado'], rows, 'base_integrada')
