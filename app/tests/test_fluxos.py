"""Fluxos completos pela janela principal (Qt offscreen)."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import helpers
from test_migracao import make_docx, make_pdf


class FlowBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setOrganizationName('GraphoriText_testes'); cls.app.setApplicationName('GraphoriText_testes')

    def setUp(self):
        from app import MainWindow
        self.tmp = tempfile.TemporaryDirectory(); self.d = Path(self.tmp.name)
        self.w = MainWindow(check_recovery=False); self.w.timer.stop(); self.w.recovery = self.d / 'recovery.graphoritext'

    def tearDown(self):
        self.drain(); self.w.dirty = False; self.w.close(); self.tmp.cleanup()

    def drain(self, timeout=120):
        self.assertTrue(helpers.drain(self.app, self.w, timeout), 'tarefa em segundo plano não terminou')

    def interpret(self, paths, mode, opts=None):
        import ingest
        return ingest.interpret(paths, mode, opts)

    def yes(self):
        from PySide6.QtWidgets import QMessageBox
        return patch('PySide6.QtWidgets.QMessageBox.question', return_value=QMessageBox.Yes)

    def run_frequencies(self, minimum=1):
        from page_analise import TermSelectionDialog
        self.w.project.summary(); dlg = TermSelectionDialog(self.w, 'frequências'); conf = dlg.configuration(); conf['minimum'] = minimum
        dlg.deleteLater(); return self.w.execute_analysis(conf)


class RawToExportFlow(FlowBase):
    def test_raw_documents_to_chart_exports(self):
        make_docx(self.d / 'P001.docx', ['A saúde da família e o retorno ao trabalho exigem apoio.', 'Saúde da família.'])
        (self.d / 'P002.txt').write_text('Retorno ao trabalho e saúde da família. Apoio da rede de saúde.', encoding='utf-8')
        make_pdf(self.d / 'P003.pdf', ['A rede de apoio garante o retorno ao trabalho com saúde da família.'])
        it = self.interpret(sorted(self.d.glob('P00*')), 'documentos')
        self.assertEqual(len(it.rows), 3); self.assertFalse(it.failures)
        # revisão da extração: o pesquisador corrige um texto antes da preparação
        self.w.apply_interpretation(it, files='3 arquivos', language='pt')
        p = self.w.project; self.assertEqual(p.data['source']['file'], '3 arquivos'); self.assertEqual(self.w.page_key(), 'corpus')
        self.w.apply_cells([(0, 'Texto', p.data['rows'][0]['Texto'] + ' Texto revisado.')], 'Revisar extração')
        page = self.w.compounds; self.w.go('compounds'); page.minimum.setValue(2); page.scan(); self.drain()
        terms = {r['Termo'] for r in page.rows}
        self.assertIn('saúde da família', terms); self.assertIn('retorno ao trabalho', terms)
        page.manual.setText('rede de apoio'); page.add(); self.drain()
        for r in page.rows:
            if r['Termo'] in ('saúde da família', 'retorno ao trabalho'):
                page.set_decision(r['Termo'], 'Confirmado')
        page.prepare(); self.drain()
        self.assertEqual(p.preparation_state()[0], 'válida')
        self.assertIn('Indique possíveis erros', ' '.join(p.analysis_blockers()).replace('Faça a indicação de possíveis erros', 'Indique possíveis erros'))
        self.w.normalization.detect(); self.drain(); self.assertTrue(p.ready_for_analysis())
        eff = ' '.join(r['Texto'] for r in p.effective_rows())
        self.assertIn('saúde_da_família', eff); self.assertIn('rede_de_apoio', eff); self.assertIn('retorno_ao_trabalho', eff)
        self.assertNotIn('saúde_da_família', ' '.join(r['Texto'] for r in p.data['rows']))  # base de trabalho intacta
        an = self.run_frequencies()
        self.assertEqual(self.w.page_key(), 'charts'); self.assertTrue(any(r['Palavra'] == 'saúde_da_família' for r in an['rows']))
        from page_analise import TermSelectionDialog
        dlg = TermSelectionDialog(self.w, 'similitude'); conf = dlg.configuration(); conf.update(minimum=1, size=10); dlg.deleteLater()
        self.w.execute_analysis(conf); self.drain()
        sim = p.data['analyses'][-1]; self.assertEqual(sim['method_key'], 'similitude'); self.assertTrue(sim['result']['edges'])
        self.assertEqual(sim['revision'], an['revision'])  # mesma base → revisão compartilhada
        ed = self.w.editor; self.assertTrue(any(e['role'] == 'node' for e in ed.elements))
        out = self.d / 'out'; out.mkdir()
        ed.svg(str(out / 'g.svg')); ed.png(str(out / 'g.png'), width=1600); ed.pdf(str(out / 'g.pdf'))
        from xml.etree.ElementTree import parse
        root = parse(out / 'g.svg').getroot()
        self.assertEqual(len(root.findall('{http://www.w3.org/2000/svg}g')), len(ed.items))
        meta = json.loads(root.find('{http://www.w3.org/2000/svg}metadata').text); self.assertEqual(meta['versao'], 'original')
        from PySide6.QtGui import QImage
        img = QImage(str(out / 'g.png')); self.assertEqual(img.width(), 1600)
        import fitz
        with fitz.open(out / 'g.pdf') as doc:
            # Vetorial e sem imagem. Na plataforma nativa do Windows o texto é embutido como texto;
            # no Qt offscreen (testes) as fontes viram contornos.
            self.assertEqual(len(doc), 1); self.assertFalse(doc[0].get_images())
            self.assertTrue('saúde' in doc[0].get_text() or doc[0].get_drawings())
        self.w.go('verify'); self.w.verify.verify()
        path = self.d / 'iramuteq.txt'
        with patch('page_preparo.QFileDialog.getSaveFileName', return_value=(str(path), '')):
            self.w.verify.export_iramuteq()
        self.drain()
        from core import import_corpus
        cols, rows = import_corpus(path)
        self.assertEqual([r['ID'] for r in rows], ['p001', 'p002', 'p003']); self.assertIn('saúde_da_família', rows[0]['Texto'])
        self.assertTrue((self.d / 'iramuteq_correspondencia_ids.csv').exists())
        rep = p.report(); self.assertIn('saúde da família', rep); self.assertIn('Resposta do pesquisador', rep)


class TableAndPreparedFlows(FlowBase):
    def test_existing_table_variables_preparation_analysis(self):
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active; ws.append(['codigo', 'resposta', 'grupo', 'idade'])
        for i, (t, g) in enumerate([('O cuidado em saúde mental exige escuta.', 'A'), ('Saúde mental e escuta qualificada.', 'B'), ('Escuta e cuidado em saúde mental.', 'A')], 1):
            ws.append([f'R{i:03d}', t, g, str(20 + i)])
        wb.save(self.d / 't.xlsx')
        it = self.interpret([self.d / 't.xlsx'], 'tabela', dict(text_column='resposta', id_column='codigo'))
        self.w.apply_interpretation(it, files='t.xlsx', language='pt'); p = self.w.project
        self.assertEqual(p.data['columns'], ['ID', 'Texto', 'grupo', 'idade'])
        self.w.add_sheet_column = self.w.add_sheet_column  # configuração de variáveis
        self.w.structure_change(p.data['columns'] + ['turno'], [dict(r, turno='manhã') for r in p.data['rows']], 'Adicionar variável', text=False)
        helpers.prepare(p, ['saúde mental']); self.w.changed(text=True)
        an = self.run_frequencies()
        self.assertTrue(any(r['Palavra'] == 'saúde_mental' and r['Textos'] == 3 for r in an['rows']))
        rev = p.revision(an['revision']); self.assertEqual(rev['rows'][0]['turno'], 'manhã')

    def test_prepared_iramuteq_corpus_no_repeated_transformations(self):
        src = '**** *id_001 *grupo_a\nA saúde_da_família e o retorno_ao_trabalho.\n**** *id_002 *grupo_b\nsaúde_da_família sempre.\n'
        (self.d / 'c.txt').write_text(src, encoding='utf-8')
        it = self.interpret([self.d / 'c.txt'], 'iramuteq')
        self.assertTrue(it.prepared_hint)
        self.w.apply_interpretation(it, declared=True, files='c.txt', language='pt'); p = self.w.project
        self.w.normalization.detect(); self.drain()
        self.assertEqual(p.preparation_state()[0], 'válida'); self.assertTrue(p.data['preparation']['declared'])
        self.assertEqual([r['Texto'] for r in p.effective_rows()], [r['Texto'] for r in it.rows])  # nada transformado
        self.w.go('verify'); self.assertTrue(self.w.verify.verify())
        an = self.run_frequencies()
        self.assertEqual(next(r for r in an['rows'] if r['Palavra'] == 'saúde_da_família')['Frequência'], 2)
        review = p.data['compounds']['review']; self.assertEqual(review['saúde da família']['Decisão'], 'Confirmado')


class ExternalResultFlow(FlowBase):
    def test_external_svg_and_png_import_edit_export(self):
        import graphics as G
        from PySide6.QtWidgets import QMessageBox
        from PySide6.QtGui import QImage, QPainter, QColor, QFont
        src = G.frequency_chart([dict(Palavra='apoio', Frequência=3, Textos=1)])
        svg = G.to_svg(src, {}, (0, 0, 1000, 700))
        (self.d / 'ext.svg').write_text(svg, encoding='utf-8')
        with patch('editor.QMessageBox.information'):
            self.w.editor.import_external(str(self.d / 'ext.svg'))
        ed = self.w.editor; chart = ed.chart
        self.assertEqual(chart['source'], 'arquivo externo: ext.svg'); self.assertIsNone(chart['analysis']); self.assertEqual(len(ed.items), len(src))
        with patch('editor.QMessageBox.question', return_value=QMessageBox.Yes):
            ed.enable()
        k = next(i for i, e in enumerate(ed.elements) if e['type'] == 'text' and e['font'] == 24)
        ed.items[k].setSelected(True); ed.p_size.setValue(30); ed.properties()
        self.assertTrue(chart['manual_edit']); self.assertEqual(chart['original'][k]['font'], 24)
        ed.svg(str(self.d / 'ed.svg'))
        meta = (self.d / 'ed.svg').read_text(encoding='utf-8'); self.assertIn('"versao": "editada"', meta); self.assertIn('arquivo externo', meta)
        img = QImage(400, 200, QImage.Format_RGB32); img.fill(QColor('white'))
        pt = QPainter(img); pt.setPen(QColor('black')); pt.drawLine(20, 100, 380, 100); pt.setFont(QFont('Arial', 20)); pt.drawText(150, 60, 'saúde'); pt.end()
        img.save(str(self.d / 'ext.png'))
        with patch('editor.QMessageBox.information'):
            ed.import_external(str(self.d / 'ext.png'), dict(ocr=False, connections=True, chd=False))
            self.drain()
        base = ed.chart['edited'][0]
        self.assertEqual(base['type'], 'image'); self.assertTrue(base['locked']); self.assertIn(base['asset'], self.w.project.data['assets'])
        self.assertTrue(any(e['role'] == 'reconstruído' for e in ed.chart['edited']))
        self.assertIn('aproximada', ed.chart['import_report']['recuperacao'])


class PersistenceFlow(FlowBase):
    def test_save_close_reopen_keeps_everything(self):
        from PySide6.QtWidgets import QMessageBox
        from PySide6.QtGui import QColor
        self.w.example(); p = self.w.project
        page = self.w.compounds; page.manual.setText('retorno ao trabalho'); page.add(); self.drain(); page.prepare(); self.drain()
        import normalization as N
        self.w.normalization.detect(); self.drain()
        sug = p.data['normalization']['suggestions']
        if sug:
            sug[0]['Decisão'] = 'Manter'; sug[0]['Justificativa'] = 'decisão do pesquisador'
        p.decide('Excluir negação da análise X', 'Justificativa escrita pelo pesquisador')
        an = self.run_frequencies()
        ed = self.w.editor
        with patch('editor.QMessageBox.question', return_value=QMessageBox.Yes):
            ed.enable()
        ed.items[2].setSelected(True)
        with patch('editor.QColorDialog.getColor', return_value=QColor('#ff0000')):
            ed.color('color')
        ed.layers.topLevelItem(0).setText(0, 'Título renomeado')
        before = json.loads(json.dumps(p.to_disk()))
        path = self.d / 'p.graphoritext'; self.w.path = str(path); self.assertTrue(self.w.save()); self.w.close()
        from app import MainWindow
        self.w = MainWindow(check_recovery=False); self.w.timer.stop(); self.w.recovery = self.d / 'r.graphoritext'
        self.w.open_project(str(path)); self.drain()
        q = self.w.project; after = json.loads(json.dumps(q.to_disk()))
        for k in ('rows', 'revisions', 'decisions', 'compounds', 'preparation', 'normalization', 'analyses', 'charts', 'analysis_configs', 'blobs'):
            self.assertEqual(before[k], after[k], k)
        self.assertEqual(q.data['charts'][-1]['edited'][0]['name'], 'Título renomeado')
        self.assertEqual(q.data['charts'][-1]['edited'][2]['color'], '#ff0000'); self.assertTrue(q.data['charts'][-1]['manual_edit'])
        self.assertEqual(q.preparation_state()[0], 'válida'); self.assertTrue(q.revision_rows(an['revision']))

    def test_autosave_recovery_and_inconsistent_file(self):
        self.w.example(); self.w.autosave(); self.drain()
        self.assertTrue(self.w.recovery.exists())
        self.w.load_recovery(); self.assertEqual(len(self.w.project.data['rows']), 3)
        bad = self.d / 'bad.graphoritext'; bad.write_text('{"format":"OUTRO"}', encoding='utf-8')
        with patch('app.QMessageBox.warning') as warn:
            self.w.dirty = False; self.w.open_project(str(bad)); self.drain()
        self.assertTrue(warn.called); self.assertEqual(len(self.w.project.data['rows']), 3)  # projeto atual preservado


class SelectionAndCancelFlow(FlowBase):
    def test_selection_persists_filter_sort_page_and_methods_independent(self):
        self.w.example(); page = self.w.compounds; self.w.go('compounds'); page.minimum.setValue(2); page.scan(); self.drain()
        page.manual.setText('políticas públicas'); page.add(); self.drain()
        model = page.panel.model; model.page_size = 1; model.set_filter('')
        rec = next(r for r in model.all if r['Termo'] == 'políticas públicas')
        page.panel.search.setText('políticas'); model.set_filter('políticas'); model.sort(2)
        self.assertEqual(model.record(0)['Termo'], 'políticas públicas'); self.assertTrue(model.record(0)['Confirmar'])
        page.filter_dec.setCurrentIndex(1); self.assertEqual(len(model.view), 0); page.filter_dec.setCurrentIndex(0)
        model.set_filter(''); model.set_page(model.pages() - 1); self.assertTrue(rec['Confirmar'])
        page.prepare(); self.drain(); self.w.normalization.detect(); self.drain()
        from page_analise import TermSelectionDialog
        self.w.project.summary()
        d1 = TermSelectionDialog(self.w, 'frequências'); c1 = d1.configuration(); c1['selected']['apoio'] = False; c1['minimum'] = 1; self.w.execute_analysis(c1)
        cfgs = self.w.project.data['analysis_configs']; self.assertIn('frequências', cfgs); self.assertNotIn('similitude', cfgs)
        d2 = TermSelectionDialog(self.w, 'similitude'); self.assertTrue(d2.configuration()['selected'].get('apoio'))  # não herda de outro método
        d3 = TermSelectionDialog(self.w, 'frequências', previous=cfgs['frequências']); self.assertFalse(d3.configuration()['selected']['apoio'])  # reutilização explícita
        d4 = TermSelectionDialog(self.w, 'frequências'); self.assertTrue(d4.configuration()['selected']['apoio'])
        for d in (d1, d2, d3, d4):
            d.deleteLater()

    def test_cancel_scan_and_failed_import_change_nothing(self):
        from core import Project
        p = Project(); p.data['rows'] = [dict(ID=f'{i:05d}', Texto=('palavra%d outra coisa aqui. ' % (i % 50)) * 400) for i in range(6000)]
        p.ensure_uids(); self.w.set_project(p)
        from PySide6.QtCore import QTimer
        fired = []
        page = self.w.compounds; page.scan(); start = time.monotonic()
        QTimer.singleShot(300, lambda: (fired.append(round(time.monotonic() - start, 2)), self.w.cancel_jobs())); self.drain()
        self.assertLess(time.monotonic() - start, 3)  # a interface respondeu e o cancelamento foi atendido
        self.assertIsNone(p.data['compounds']['scan']); self.assertFalse(self.w.busy)
        (self.d / 'x.csv').write_text('a;b\n1;2\n', encoding='utf-8')
        with patch('app.QFileDialog.getOpenFileName', return_value=(str(self.d / 'x.csv'), '')), patch('app.QMessageBox.question') as q, \
                patch('app.QMessageBox.warning') as warn:
            from PySide6.QtWidgets import QMessageBox
            q.return_value = QMessageBox.Yes
            self.w.import_data(); self.drain()
        self.assertTrue(warn.called); self.assertEqual(len(self.w.project.data['rows']), 6000)


class ExportFlow(FlowBase):
    def test_export_runs_in_background_with_discreet_indicator(self):
        from core import Project
        p = Project(); p.data['rows'] = [dict(ID=f'{i:05d}', Texto='a') for i in range(30000)]; p.ensure_uids(); self.w.set_project(p)
        self.w.go('corpus'); path = self.d / 'corpus.xlsx'
        with patch('ui_common.QFileDialog.getSaveFileName', return_value=(str(path), '')):
            self.w.export('corpus')
            self.assertTrue(self.w.job_box.isVisibleTo(self.w)); self.assertIn('XLSX', self.w.job_label.toolTip())
            self.drain()
        self.assertTrue(path.exists()); self.assertFalse(self.w.job_box.isVisibleTo(self.w))
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True); n = sum(1 for _ in wb['Tabela'].values); wb.close(); self.assertEqual(n, 30001)


class ClarityFlow(FlowBase):
    def test_vocab_export_explains_itself_and_guide_follows_state(self):
        self.w.example(); self.w.go('vocab'); self.drain()
        guide = self.w.guides['vocab'].text.text()
        self.assertIn('compostos ainda não foram revisados', guide)
        cats = {r['Categoria'] for r in self.w.pages['vocab']['rows']}
        self.assertNotIn('Revisão de compostos pendente', cats); self.assertIn('Palavra de conteúdo', cats)
        path = self.d / 'vocab.xlsx'
        with patch('ui_common.QFileDialog.getSaveFileName', return_value=(str(path), '')):
            self.w.export('vocab'); self.drain()
        self.assertTrue(self.w._export_box.isVisible())  # confirmação não-modal com Abrir arquivo/pasta
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True); readme = {r[0]: r[1] for r in wb['Leia-me'].values if r and r[0]}; wb.close()
        self.assertIn('Frequência', readme); self.assertIn('Textos', readme); self.assertIn('Base usada', readme)
        self.w._export_box.close()
        self.w.go('compounds'); self.assertIn('Etapa 1 de 3', self.w.guides['compounds'].text.text())
        helpers.prepare(self.w.project, ['retorno ao trabalho']); self.w.changed()
        self.assertIn('Pronto: compostos aplicados', self.w.guides['compounds'].text.text())


class MethodOrderFlow(FlowBase):
    def test_language_compounds_errors_then_stopwords(self):
        from core import Project
        from page_analise import TermSelectionDialog
        p = Project(); p.data['rows'] = [dict(ID='001', Texto='Não há saúde da família sem apoio. A saúde da família e o trabalho. Saude da familia.')]
        p.ensure_uids(); self.w.set_project(p)
        b = p.analysis_blockers(); self.assertTrue(b[0].startswith('Informe o idioma'))
        self.w.set_language('pt'); self.assertTrue(p.analysis_blockers()[0].startswith('Revise e aplique'))
        helpers.prepare(p, ['saúde da família'], indicate=False); self.w.changed()
        self.assertEqual(p.analysis_blockers(), ['Faça a indicação de possíveis erros de redação (etapa "Erros e variantes").'])
        self.assertFalse(p.ready_for_analysis())
        with patch('app.QMessageBox.information') as info:
            self.w.analyze()
        self.assertIn('erros de redação', info.call_args[0][2]); self.assertEqual(self.w.page_key(), 'normalization')
        self.w.normalization.detect(); self.drain(); self.assertTrue(p.ready_for_analysis())
        self.assertTrue(any(s['Forma'] == 'saude' for s in p.data['normalization']['suggestions']))  # erro indicado antes das stopwords
        p.summary(); d = TermSelectionDialog(self.w, 'frequências'); conf = d.configuration()
        cats = {r['Palavra']: (r['Categoria'], r['Selecionada']) for r in d.rows}
        self.assertEqual(cats['da'], ('Palavra vazia — indicada para remoção', False))
        self.assertTrue(cats['não'][1]); self.assertIn('Negação', cats['não'][0])  # negação mantida
        self.assertTrue(cats['saúde_da_família'][1])  # composto nunca é stopword
        self.assertGreater(conf['stopwords_removed'], 0); d.deleteLater()
        an = self.w.execute_analysis(conf)
        self.assertEqual(an['language'], 'pt'); self.assertEqual(an['stopwords']['source'], 'stopwords_portugues_ingles_ampliada.txt')
        self.w.set_language('en'); self.assertFalse(p.errors_indicated())  # outro idioma: nova indicação exigida

    def test_english_rules(self):
        import normalization as N
        rows = [dict(ID='1', Texto='studies study study study study study saude saúde saúde saúde saúde')]
        en = {(s['Forma'], s['Destino sugerido']) for s in N.detect(rows, dict(language='en'))}
        self.assertIn(('studies', 'study'), en); self.assertNotIn(('saude', 'saúde'), en)


class KeyboardFlow(FlowBase):
    def test_sidebar_keyboard_and_shortcuts(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        self.w.show(); self.w.example(); self.w.go('home'); self.w.nav.setFocus(); self.app.processEvents()
        QTest.keyClick(self.w.nav, Qt.Key_Down); QTest.keyClick(self.w.nav, Qt.Key_Down); self.app.processEvents()
        self.assertEqual(self.w.page_key(), 'corpus')  # o cabeçalho de grupo é pulado
        t = self.w.pages['corpus']['table']; t.setFocus(); t.setCurrentIndex(t.model().index(0, 2))
        QTest.keyClick(t, Qt.Key_Delete); self.assertEqual(self.w.project.data['rows'][0]['Grupo'], '')
        QTest.keyClick(t, Qt.Key_Z, Qt.ControlModifier); self.assertEqual(self.w.project.data['rows'][0]['Grupo'], 'A')
        self.w.dirty = False


class ChartStyleFlow(FlowBase):
    def test_style_dialog_and_restyle_keeps_data(self):
        from core import Project
        from PySide6.QtWidgets import QMessageBox
        p = Project(); p.data['rows'] = [dict(ID=f'{i:03d}', Texto='Saúde da família e apoio da rede. Cuidado e apoio. ' * 3 + f'tema{i}')
                                         for i in range(4)]
        p.ensure_uids(); self.w.set_project(p); self.w.set_language('pt'); helpers.prepare(p, ['saúde da família']); self.w.changed()
        an = self.run_frequencies(); ed = self.w.editor
        self.assertEqual(ed.chart['style']['template'], 'GraphoriText (padrão)'); self.w.charts_page.refresh(); self.assertTrue(self.w.charts_page.style_btn.isEnabled())
        values = {e['data_ref']: e['text'] for e in ed.elements if e['role'] == 'value'}
        with patch('style_dialog.user_templates', return_value={}), patch('style_dialog.save_user_templates'):
            from style_dialog import StyleDialog
            dlg = StyleDialog(self.w, 'frequências', an, ed.chart['style'])
            names = [dlg.gallery.item(i).data(0x0100) for i in range(dlg.gallery.count())]
            self.assertIn('Nature', names); self.assertIn('IRaMuTeQ clássico', names); self.assertNotIn('Halos de comunidades', names)
            item = next(dlg.gallery.item(i) for i in range(dlg.gallery.count()) if dlg.gallery.item(i).data(0x0100) == 'Science')
            dlg.gallery.setCurrentItem(item); self.assertEqual(dlg.params['freq_form'], 'Colunas verticais')
            dlg.widgets['value_labels'][0].setCurrentText('Fora da barra'); dlg.widgets['title_text'][0].setText('Meu título')
            dlg.widgets['bar_radius'][0].setValue(9); style = dlg.chosen_style(); dlg.deleteLater()
        self.assertEqual((style['template'], style['params']['bar_radius']), ('Science', 9))
        ed.apply_style(style)
        self.assertEqual(ed.chart['style']['params']['title_text'], 'Meu título')
        self.assertTrue(any(e.get('text') == 'Meu título' for e in ed.elements))
        self.assertEqual({e['data_ref']: e['text'] for e in ed.elements if e['role'] == 'value'}, values)  # números iguais
        self.assertEqual(p.data['analyses'][-1]['rows'], an['rows'])
        # gráfico com edição manual: o novo estilo pode virar uma cópia, preservando o editado
        ed.chart['manual_edit'] = True; n = len(p.data['charts'])
        with patch('editor.QMessageBox.exec'), patch('editor.QMessageBox.clickedButton', new=lambda box: box.buttons()[0]):
            ed.apply_style(dict(template='Nature', params=__import__('chart_styles').style_from_template('Nature', 'frequências')))
        self.assertEqual(len(p.data['charts']), n + 1); self.assertTrue(p.data['charts'][n - 1]['manual_edit'])
        self.assertEqual(ed.chart['style']['template'], 'Nature')
        out = self.d / 'n.png'; ed.png(str(out), width=800); self.assertTrue(out.exists())


class IramuteqMethodsFlow(FlowBase):
    def make_project(self):
        from core import Project
        import random
        rnd = random.Random(3)
        temas = {'saude': 'paciente hospital cuidado enfermagem tratamento doença médico saúde clínica remédio'.split(),
                 'escola': 'aluno professor escola aula ensino aprendizagem turma currículo leitura caderno'.split(),
                 'trabalho': 'emprego salário empresa trabalhador chefe contrato jornada sindicato carreira renda'.split()}
        rows = []
        for i in range(36):
            tema = list(temas)[i % 3]
            frases = []
            for _ in range(12):
                ws = rnd.sample(temas[tema], 6) + rnd.sample('o a de que e para com uma um não'.split(), 3)
                rnd.shuffle(ws); frases.append(' '.join(ws).capitalize() + '.')
            rows.append(dict(ID=f'{i:03d}', Texto=' '.join(frases), grupo=tema))
        p = Project(); p.data['rows'] = rows; p.data['columns'] = ['ID', 'Texto', 'grupo']; p.ensure_uids(); self.w.set_project(p)
        self.w.set_language('pt'); helpers.prepare(p); self.w.changed(); p.summary()
        return p

    def run_method(self, method, **extra):
        from page_analise import TermSelectionDialog
        d = TermSelectionDialog(self.w, method); conf = d.configuration(); conf.update(extra); d.deleteLater()
        self.w.execute_analysis(conf); self.drain()
        return self.w.project.data['analyses'][-1]

    def test_all_new_methods_charts_and_tables(self):
        import chart_styles as S
        p = self.make_project()
        self.w.analyze('estatisticas'); self.drain()
        st = p.data['analyses'][-1]; self.assertEqual(st['method_key'], 'estatisticas')
        self.assertEqual(next(r['Valor'] for r in st['result']['summary'] if r['Medida'] == 'Textos'), 36)
        nv = self.run_method('nuvem', top=20); self.assertEqual(len(nv['rows']), 20)
        chd = self.run_method('chd', size=12, classes=6, minimum=2)
        r = chd['result']; self.assertGreaterEqual(len(r['classes']), 2); self.assertGreater(r['stats']['percentual_classificado'], 50)
        # cada classe deve reunir um tema: as formas mais típicas de uma classe vêm do mesmo tema
        temas = {'paciente': 's', 'hospital': 's', 'cuidado': 's', 'enfermagem': 's', 'tratamento': 's', 'doença': 's', 'médico': 's', 'saúde': 's',
                 'clínica': 's', 'remédio': 's', 'aluno': 'e', 'professor': 'e', 'escola': 'e', 'aula': 'e', 'ensino': 'e', 'aprendizagem': 'e',
                 'turma': 'e', 'currículo': 'e', 'leitura': 'e', 'caderno': 'e'}
        for c in r['classes']:
            top = [x['Forma'] for x in r['profiles'] if x['Classe'] == c['Classe'] and x['Chi2'] > 0][:5]
            self.assertEqual(len({temas.get(t, 't') for t in top}), 1, top)
        sp = self.run_method('especificidades', variable='grupo', minimum=2)
        self.assertEqual(sorted(sp['result']['mods']), ['escola', 'saude', 'trabalho'])
        spec = {x['Forma']: x for x in sp['result']['specificities']}
        self.assertGreater(spec['professor']['escola'], 2); self.assertLess(spec['professor']['saude'], 0)
        kinds = {c['kind'] for c in p.data['charts']}
        self.assertEqual(kinds, {'zipf', 'nuvem', 'dendrograma', 'afc'})
        for an in (st, nv, chd, sp):
            self.assertTrue(self.w.result_tables(an))
        for c in p.data['charts']:
            an = next(a for a in p.data['analyses'] if a['id'] == c['analysis'])
            for name in S.template_names(c['kind']):
                els = S.build(c['kind'], an, S.style_from_template(name, c['kind']))
                self.assertTrue(any(e['role'] in ('label', 'node') for e in els), (c['kind'], name))
        dendro = next(c for c in p.data['charts'] if c['kind'] == 'dendrograma'); self.w.editor.load(dendro)
        st2 = S.style_from_template('Nature', 'dendrograma'); st2.update(dendro_layout='Horizontal', dendro_show_chi2=True)
        self.w.editor.apply_style(dict(template='Nature', params=st2), ask=False)
        self.assertTrue(any('Classe 1' == e.get('text') for e in self.w.editor.elements))
        self.assertIn('classes', self.w.project.report())
        # 0.9: todos os tipos de dendrograma e de ramos
        for layout in S.DENDRO_LAYOUTS:
            for branch in ('Em ângulo reto', 'Diagonais (cladograma)', 'Curvos'):
                st3 = S.style_from_template('GraphoriText (padrão)', 'dendrograma'); st3.update(dendro_layout=layout, dendro_branch=branch, dendro_pct_bars=True)
                els = S.build('dendrograma', chd, st3)
                self.assertTrue(any(e.get('text') == 'Classe 1' for e in els), layout)
                self.assertTrue(any(e['role'] == 'label' for e in els), layout); self.assertTrue(any(e['role'] == 'edge' for e in els), layout)
        # 0.9.7: barrinhas de preenchimento com o % das classes, em todos os formatos, fundos e lugares
        for layout in S.DENDRO_LAYOUTS:
            for shape in S.BAR_SHAPES:
                for track in S.BAR_TRACKS:
                    for place in S.BAR_PLACES:
                        st4 = S.style_from_template('GraphoriText (padrão)', 'dendrograma')
                        st4.update(dendro_layout=layout, dendro_pct_bars=True, dendro_bar_shape=shape, dendro_bar_track=track,
                                   dendro_bar_place=place, dendro_bar_outline=track == 'Sem fundo' or shape == 'Quadrada')
                        bars = [e for e in S.build('dendrograma', chd, st4) if e['role'] == 'pct_bar']
                        self.assertTrue(any('parte cheia' in e['name'] for e in bars), (layout, shape, track, place))
                        if place in (S.BAR_TIP, S.BAR_BOX):  # a barrinha substitui a caixa da classe
                            self.assertFalse(any(e['role'] == 'class_box' for e in S.build('dendrograma', chd, st4)), layout)
        for name in ('Barrinhas (pílula com contorno)', 'Barrinhas (quadradas, fundo escuro)', 'Barrinhas na ponta (sem caixa)',
                     'Caixa-barrinha (reta, fundo escuro)', 'Caixa-barrinha (pílula com contorno)'):
            self.assertIn(name, S.template_names('dendrograma'))
        # 0.9: listas por modalidade com p; AFC com contribuição e cos²
        lst = sp['result']['by_modality']; self.assertTrue(lst)
        row = next(x for x in lst if x['Modalidade'] == 'escola' and x['Forma'] == 'professor')
        self.assertEqual(row['Situação'], 'sobrerrepresentada'); self.assertTrue(row['p'] == '< 0,0001' or float(row['p'].replace(',', '.')) <= 0.05)
        self.assertTrue(all(abs(x['Especificidade']) >= 1.30103 for x in lst))
        titles = [t for t, _, _ in self.w.result_tables(sp)]; self.assertIn('Listas por modalidade (p)', titles)
        pts = sp['result']['afc']['points']; forms = [x for x in pts if x['Tipo'] == 'forma']
        self.assertAlmostEqual(sum(x['Ctr1'] for x in forms), 100, delta=0.5)
        self.assertTrue(all(0 <= x['Cos2_1'] <= 1.0001 for x in pts)); self.assertTrue(all(x['p'] for x in forms))
        cpts = chd['result']['afc']['points']; self.assertTrue(all('Ctr1' in x and 'p' in x for x in cpts))
        # 0.9: nomes curtos das modalidades no plano fatorial
        import chart_more as M
        self.assertEqual(M.short_name('ART-025_Silva_2020.pdf', S.AFC_NAMES[2], 16, 0), 'ART-025')
        self.assertEqual(M.short_name('Entrevista com a professora Maria.txt', S.AFC_NAMES[1], 12, 0), 'Entrevista…')
        self.assertEqual(M.short_name('qualquer', S.AFC_NAMES[3], 12, 4), 'G5')
        sta = S.style_from_template('GraphoriText (padrão)', 'afc'); sta.update(afc_group_names=S.AFC_NAMES[3])
        els = S.build('afc', sp, sta); self.assertTrue(any(e.get('text') == 'G1' for e in els))
        self.assertTrue(any(e['role'] == 'legend' and 'G1 — ' in e.get('text', '') for e in els))


class EditedSpreadsheetFlow(FlowBase):
    """Exportar → editar fora → importar, em todas as telas com decisões; e o modo “Ampliar planilha”."""

    def setUp(self):
        super().setUp()
        from core import Project
        base = 'A saúde da família cuida da comunidade. A acessibilidade da escola melhora. A saúde é um direito e a escola também.'
        rows = [dict(ID=f'{i:03d}', grupo='a' if i % 2 else 'b', Texto=base + (' Falta acessibilidde e saude na escola.' if i == 1 else ''))
                for i in range(1, 7)]
        p = Project(); p.data['rows'] = rows; p.data['columns'] = ['ID', 'Texto', 'grupo']; p.ensure_uids(); self.w.set_project(p)
        self.w.set_language('pt')

    def importing(self, path):
        import table_import as TI
        undo = {}
        return (patch.object(TI, 'choose_file', return_value=str(path)), patch.object(TI, 'preview', return_value=True),
                patch('page_preparo.offer_undo', side_effect=lambda parent, msg, fn: undo.setdefault('fn', fn))), undo

    def run_import(self, path, fn):
        from contextlib import ExitStack
        ctx, undo = self.importing(path)
        with ExitStack() as st:
            for c in ctx:
                st.enter_context(c)
            st.enter_context(patch('PySide6.QtWidgets.QMessageBox.information'))
            fn(); self.drain()
        return undo

    def test_corpus_compounds_errors_selection_roundtrip(self):
        from core import export_table
        from openpyxl import load_workbook
        w = self.w; p = w.project
        # corpus: XLSX editado (ID numérico como o Excel faz), nova variável e novo texto
        x = self.d / 'corpus.xlsx'; export_table(str(x), ['ID', 'Texto', 'grupo'], p.data['rows'])
        wb = load_workbook(x); ws = wb.worksheets[0]; ws['A2'] = 1; ws['C2'] = 'c'; ws['D1'] = 'ano'; ws['D3'] = '2024'
        ws.append(['007', 'Um texto novo sobre a saúde da família.', 'a', '2025']); wb.save(x)
        undo = self.run_import(x, w.import_corpus_sheet)
        self.assertEqual(len(p.data['rows']), 7); self.assertEqual(p.data['rows'][0]['grupo'], 'c'); self.assertEqual(p.data['rows'][0]['ID'], '001')
        self.assertIn('ano', p.data['columns']); self.assertEqual(p.data['rows'][1]['ano'], '2024'); self.assertEqual(p.data['rows'][-1]['ID'], '007')
        undo['fn'](); self.assertEqual(len(p.data['rows']), 6); self.assertNotIn('ano', p.data['columns'])
        # compostos: CSV editado (Sim na coluna Confirmar) e termo novo com sublinhado
        pg = w.compounds; pg.minimum.setValue(2); pg.scan(); self.drain()
        c = self.d / 'compostos.csv'; export_table(str(c), ['Confirmar', 'Decisão', 'Termo', 'Ocorrências'], pg.rows)
        lines = c.read_text(encoding='utf-8-sig').splitlines(); sep = ';' if lines[0].count(';') > lines[0].count(',') else ','
        out = [lines[0]]
        for line in lines[1:]:
            cells = line.split(sep)
            if 'saúde da família' in line:
                cells[0] = 'Sim'
            out.append(sep.join(cells))
        out.append(sep.join(['x', '', 'escola_da_comunidade', '']))
        c.write_text('\n'.join(out), encoding='utf-8')
        self.run_import(c, pg.import_decisions)
        rv = p.data['compounds']['review']
        self.assertEqual(rv['saúde da família']['Decisão'], 'Confirmado'); self.assertEqual(rv['escola da comunidade']['Decisão'], 'Confirmado')
        self.assertIn('planilha importada', rv['escola da comunidade']['Origem'])
        pg.prepare(); self.drain()
        # erros e variantes: XLSX editado (aplicar + destino final + justificativa; uma decisão inválida)
        nz = w.normalization; nz.detect(); self.drain()
        sugs = p.data['normalization']['suggestions']; e = self.d / 'erros.xlsx'
        export_table(str(e), ['Decisão', 'Categoria', 'Forma', 'Destino sugerido', 'Destino final', 'Justificativa', 'ID'], sugs)
        wb = load_workbook(e); ws = wb.worksheets[0]; hdr = [cl.value for cl in ws[1]]
        for row in ws.iter_rows(min_row=2):
            vals = dict(zip(hdr, row))
            if vals['Forma'].value == 'acessibilidde':
                vals['Decisão'].value = 'aplicar'; vals['Destino final'].value = 'acessibilidade'; vals['Justificativa'].value = 'Digitação'
            if vals['Forma'].value == 'saude':
                vals['Decisão'].value = 'talvez?'
        wb.save(e)
        undo = self.run_import(e, nz.import_decisions)
        s = next(s for s in p.data['normalization']['suggestions'] if s['Forma'] == 'acessibilidde')
        self.assertEqual((s['Decisão'], s['Destino final'], s['Justificativa']), ('Aplicar', 'acessibilidade', 'Digitação'))
        undo['fn'](); s = next(s for s in p.data['normalization']['suggestions'] if s['Forma'] == 'acessibilidde'); self.assertEqual(s['Decisão'], 'Pendente')
        # seleção de palavras (stopwords) por planilha
        from page_analise import TermSelectionDialog
        import table_import as TI
        sel = self.d / 'selecao.csv'; sel.write_text('Palavra;Selecionada\nda;Sim\nescola;Não\ninexistente;Sim\n', encoding='utf-8')
        d = TermSelectionDialog(w, 'frequências')
        with patch.object(TI, 'choose_file', return_value=str(sel)), patch.object(TI, 'preview', return_value=True):
            d.import_selection()
        state = {r['Palavra']: r['Selecionada'] for r in d.rows}
        self.assertTrue(state['da']); self.assertFalse(state['escola']); d.deleteLater()
        # lista de stopwords em planilha
        import stopwords as SW
        lst = self.d / 'lista.xlsx'; export_table(str(lst), ['Palavra'], [dict(Palavra='de'), dict(Palavra='que')])
        self.assertEqual(SW.read_list(lst), ['de', 'que'])

    def test_reader_is_tolerant(self):
        import table_import as TI
        f = self.d / 'latin.csv'; f.write_bytes('Código\tDECISÃO\n1\tSIM\n'.encode('cp1252'))
        cols, rows = TI.read_table(f)
        self.assertEqual(TI.find_col(cols, 'Codigo'), 'Código'); self.assertEqual(TI.find_col(cols, 'Decisão'), 'DECISÃO')
        self.assertTrue(TI.parse_bool(rows[0]['DECISÃO'])); self.assertEqual(TI.parse_choice('aplicado', TI.NORM_DECISIONS), 'Aplicar')
        self.assertTrue(TI.id_index(['001', '002'])('1') == '001')
        from core import export_table
        long = 'x' * 40000; y = self.d / 'longo.xlsx'
        export_table(str(y), ['ID', 'Texto'], [dict(ID='1', Texto=long)], xlsx_policy='dividir')
        cols, rows = TI.read_table(y); self.assertEqual(cols, ['ID', 'Texto']); self.assertEqual(rows[0]['Texto'], long)

    def test_real_preview_dialog_from_a_page(self):
        import table_import as TI
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        QTimer.singleShot(300, lambda: QApplication.activeModalWidget().accept())
        ok = TI.preview(self.w.compounds, 'Teste', 'intro', [dict(Linha=2, Item='a', Campo='Decisão', Antes='Pendente', Depois='Confirmado')],
                        [dict(Linha=3, Item='b', Situação='inválido')])
        self.assertTrue(ok)

    def test_space_controls_hide_and_restore(self):
        w = self.w; w.go('compounds'); sc = w.space['compounds']
        heading = sc.hide[0]
        sc.btn.setChecked(True)
        self.assertFalse(heading.isVisibleTo(w.compounds)); self.assertTrue(w.guides['compounds'].suppressed)
        self.assertTrue(all(not b.isVisibleTo(w.compounds) for b in w.compounds.fb_widgets))
        self.assertTrue(w.compounds.panel.isVisibleTo(w.compounds)); self.assertTrue(w.compounds.prepare_btn.isVisibleTo(w.compounds))
        w.update_guide(); self.assertFalse(w.guides['compounds'].isVisibleTo(w.compounds))
        sc.cbtn.setChecked(False); self.assertFalse(w.compounds.ctx.isVisibleTo(w.compounds))
        sc.btn.setChecked(False); sc.cbtn.setChecked(True)
        self.assertTrue(heading.isVisibleTo(w.compounds))
        self.assertTrue(set(w.space) >= {'corpus', 'vocab', 'compounds', 'normalization', 'verify', 'kwic', 'results'})


class EditorWindowFlow(FlowBase):
    """0.9: edição numa janela própria (painéis, ferramentas, estilo ao vivo) e similitude com contorno justo e curvas."""

    def test_editor_window_tools_and_style_panel(self):
        from PySide6.QtCore import QPointF
        from PySide6.QtWidgets import QMessageBox
        from core import Project
        p = Project(); p.data['rows'] = [dict(ID=f'{i:03d}', Texto='Saúde da família e apoio da rede. Cuidado e apoio. ' * 3 + f'tema{i}')
                                         for i in range(4)]
        p.ensure_uids(); self.w.set_project(p); self.w.set_language('pt'); helpers.prepare(p, ['saúde da família']); self.w.changed()
        self.run_frequencies(); ed = self.w.editor; win = self.w.editor_window
        self.w.go('charts'); self.w.charts_page.refresh(); self.assertEqual(self.w.charts_page.list.count(), len(p.data['charts']))
        self.w.charts_page.open_editor(); self.assertTrue(win.isVisible()); self.assertIs(win.centralWidget(), ed)
        self.assertEqual(set(win.docks), {'style', 'props', 'layers', 'about'})
        # painel Estilo: escolher um modelo redesenha o gráfico na hora, sem janela de prévia
        panel = win.style_panel
        names = [panel.gallery.item(i).data(0x0100) for i in range(panel.gallery.count())]; self.assertIn('Nature', names)
        item = next(panel.gallery.item(i) for i in range(panel.gallery.count()) if panel.gallery.item(i).data(0x0100) == 'Science')
        panel.pick_template(item); self.assertEqual(ed.chart['style']['template'], 'Science')
        panel.widgets['bar_radius'][0].setValue(7); panel.emit_style(); self.assertEqual(ed.chart['style']['params']['bar_radius'], 7)
        self.assertEqual(panel.kind, 'frequências')
        # ferramentas: sem habilitar a edição, nada é desenhado
        n = len(ed.elements)
        with patch('editor.QMessageBox.question', return_value=QMessageBox.No):
            win.set_tool('rect'); self.assertFalse(ed.enable())
        with patch('editor.QMessageBox.question', return_value=QMessageBox.Yes):
            self.assertTrue(ed.enable())
        ed.add_shape('rect', QPointF(100, 100), QPointF(220, 160)); self.assertEqual(len(ed.elements), n + 1)
        self.assertEqual(ed.elements[-1]['type'], 'rect'); self.assertEqual(ed.selected_indexes(), [n])
        ed.duplicate(); self.assertEqual(len(ed.elements), n + 2); self.assertEqual(ed.elements[-1]['x'], ed.elements[-2]['x'] + 12)
        ed.nudge(10, 0); ed.delete_selected(); self.assertEqual(len(ed.elements), n + 1)
        with patch('editor.QInputDialog.getText', return_value=('Nota do autor', True)):
            ed.add_text(QPointF(300, 300))
        self.assertEqual(ed.elements[-1]['text'], 'Nota do autor'); self.assertEqual(ed.elements[-1]['role'], 'annotation')
        ed.undo_edit(); self.assertEqual(len(ed.elements), n + 1); self.assertTrue(ed.chart['manual_edit'])
        # 0.9.9: alças (redimensionar/girar), barra da seleção com fonte, tamanho e cores
        win.set_tool('select'); ti = next(i for i, e in enumerate(ed.elements) if e['type'] == 'text' and not e.get('locked')); ed.scene.clearSelection(); ed.items[ti].setSelected(True)
        self.assertEqual(len(ed.view.handles()), 4); f0 = ed.elements[ti]['font']
        ed.scale_by(2.0); self.assertAlmostEqual(ed.elements[ti]['font'], round(f0 * 2, 1), delta=0.2); self.assertEqual(ed.elements[ti]['scale'], 1)
        self.assertEqual(ed.selected_indexes(), [ti])
        ed.q_rotate.setChecked(True); self.assertEqual(ed.view.handle_mode, 'rotate')
        with patch('editor.QInputDialog.getText', return_value=('Título novo', True)):
            ed.edit_text(ti)
        self.assertEqual(ed.elements[ti]['text'], 'Título novo'); ed.scene.clearSelection(); ed.items[ti].setSelected(True)
        ed.rotate_by(30); self.assertAlmostEqual(ed.elements[ti]['angle'], 30, delta=0.01); self.assertEqual(ed.view.handle_mode, 'rotate')
        win.A['rot_l'].trigger(); self.assertAlmostEqual(ed.elements[ti]['angle'], 15, delta=0.01)
        ed.q_size.setValue(31); ed.q_size.editingFinished.emit(); self.assertEqual(ed.elements[ti]['font'], 31)
        ed.q_bigger.click(); self.assertAlmostEqual(ed.elements[ti]['font'], 34.1, delta=0.05)
        ed.q_bold.setChecked(True); self.assertTrue(ed.elements[ti]['bold'])
        from PySide6.QtGui import QColor
        with patch('editor.QColorDialog.getColor', return_value=QColor('#E13C88')):
            ed.q_color.click()
        self.assertEqual(ed.elements[ti]['color'].upper(), '#E13C88')
        ri = next(i for i, e in enumerate(ed.elements) if e['type'] == 'rect' and e.get('role') != 'background' and not e.get('locked'))
        ed.scene.clearSelection(); ed.items[ri].setSelected(True); w0 = ed.items[ri].sceneBoundingRect().width()
        st = ed.begin_transform(); r = ed.selection_rect(); ed.apply_transform(st, 'scale', 1.5, r.topLeft())
        ed.finish_transform(ed.chart['edited'], 'Redimensionar elementos')
        self.assertAlmostEqual(ed.items[ri].sceneBoundingRect().width(), w0 * 1.5, delta=1.0); self.assertAlmostEqual(ed.elements[ri]['scale'], 1.5, delta=0.01)
        win.A['fit'].trigger(); ed.view.set_zoom(2.0); self.assertAlmostEqual(ed.view.zoom(), 2.0)
        ed.select_all(); ed.nudge(1, 0); self.assertAlmostEqual(ed.view.zoom(), 2.0)  # editar não muda o zoom escolhido
        win.close(); self.assertFalse(win.isVisible())

    def test_similitude_edges_and_tight_label_background(self):
        import chart_styles as S
        import graphics as G
        res = dict(parameters=dict(size=40, index='coocorrência', graph='árvore máxima'),
                   nodes=[dict(Termo=t, Segmentos=s) for t, s in (('saúde', 30), ('família', 20), ('apoio', 12), ('rede', 8))],
                   edges=[dict(Termo_A='saúde', Termo_B='família', Índice=10), dict(Termo_A='saúde', Termo_B='apoio', Índice=6),
                          dict(Termo_A='apoio', Termo_B='rede', Índice=3)])
        pos = {'saúde': (0, 0), 'família': (1, 0.4), 'apoio': (-0.5, 1), 'rede': (-1, 1.6)}
        for style in S.EDGE_STYLES:
            for direction in S.EDGE_DIRECTIONS:
                st = S.style_from_template('GraphoriText (padrão)', 'similitude'); st.update(edge_style=style, edge_direction=direction, edge_curvature=35)
                edges = [e for e in S.similitude_chart(res, pos, st) if e['role'] == 'edge']
                self.assertEqual(len(edges), 3)
                self.assertEqual({e['type'] for e in edges}, {'line'} if style == 'Retas' else {'path'}, style)
        st = S.style_from_template('Halos de comunidades', 'similitude')
        els = S.similitude_chart(res, pos, st)
        labels = [e for e in els if e['role'] == 'label']
        self.assertTrue(all(e['halo'] > 0 and e['halo_color'] for e in labels)); self.assertFalse([e for e in els if e['role'] == 'label_bg'])
        svg = G.to_svg(els, {}, (0, 0, 1000, 700)); self.assertIn('paint-order="stroke"', svg)
        for mode in S.LABEL_BG_MODES[1:]:
            st.update(label_bg_mode=mode); els = S.similitude_chart(res, pos, st)
            self.assertTrue([e for e in els if e['role'] == 'label_bg']); self.assertTrue(all(not e.get('halo') for e in els if e['role'] == 'label'))
        st.update(label_bg=False); els = S.similitude_chart(res, pos, st)
        self.assertFalse([e for e in els if e['role'] == 'label_bg'] + [e for e in els if e.get('halo')])



class NumbersAndNucleusFlow(IramuteqMethodsFlow):
    """0.9.4: números como palavras (opção do Corpus) e a análise Núcleo de associação."""

    def test_numbers_option_changes_vocabulary(self):
        p = self.make_project()
        p.data['rows'][0]['Texto'] += ' O artigo 22 da lei. O artigo 22 de novo.'; p.text_version += 1; self.w.changed()
        helpers.prepare(p); self.w.changed()
        self.assertNotIn('22', {r['Palavra'] for r in p.vocabulary()})
        self.w.set_numbers_option(True)
        self.assertTrue(p.data['numbers']); self.assertEqual(next(r['Frequência'] for r in p.vocabulary() if r['Palavra'] == '22'), 2)
        self.assertTrue(self.w.numbers_box.isChecked())
        self.w.set_numbers_option(False); self.assertNotIn('22', {r['Palavra'] for r in p.vocabulary()})
        self.assertTrue(any('números' in (l.get('Ação', '') + l.get('Operação', '')).lower() or 'Considerar números' in str(l) for l in p.data['logs']))

    def test_nucleus_analysis_end_to_end(self):
        import chart_styles as S
        p = self.make_project()
        an = self.run_method('nucleo', core=['paciente', 'hospital'], size=12, min_cooc=2, minimum=2)
        self.assertEqual(an['method_key'], 'nucleo'); r = an['result']
        self.assertEqual(r['core'], ['paciente', 'hospital']); self.assertGreater(r['stats']['segmentos_com_nucleo'], 0)
        top = [a['Forma'] for a in r['associations'] if a['Chi2'] > 0][:5]
        saude = set('cuidado enfermagem tratamento doença médico saúde clínica remédio'.split())
        self.assertTrue(set(top) <= saude, top)  # o núcleo atrai as palavras do mesmo tema
        neg = [a for a in r['associations'] if a['Forma'] in ('aluno', 'professor')]
        self.assertTrue(all(a['Chi2'] < 0 and a['Situação'] == 'repulsão' for a in neg))
        self.assertNotIn('paciente', {a['Forma'] for a in r['associations']})
        titles = [t for t, _, _ in self.w.result_tables(an)]; self.assertIn('Associações ao núcleo', titles)
        chart = next(c for c in p.data['charts'] if c['analysis'] == an['id']); self.assertEqual(chart['kind'], 'nucleo')
        self.assertTrue(any(e.get('text') == 'paciente' and e['role'] == 'class_label' for e in chart['edited']))
        for name in S.template_names('nucleo'):
            els = S.build('nucleo', an, S.style_from_template(name, 'nucleo')); self.assertTrue(any(e['role'] == 'label' for e in els), name)
        st = S.style_from_template('GraphoriText (padrão)', 'nucleo'); st.update(nucleo_show_neg=True, nucleo_values=True, nucleo_only_sig=True)
        self.assertTrue(S.build('nucleo', an, st))
        import chart_more as M
        for layout in M.ORBIT_LAYOUTS:  # 0.9.5: todos os layouts da órbita lexical e todas as medidas
            for measure in M.ORBIT_MEASURES:
                st = S.style_from_template('GraphoriText (padrão)', 'nucleo'); st.update(nucleo_layout=layout, nucleo_measure=measure)
                els = S.build('nucleo', an, st); self.assertTrue(any(e['role'] == 'label' for e in els), (layout, measure))
        a0 = r['associations'][0]; self.assertIn('G2', a0); self.assertIn('DeltaP', a0); self.assertIn('MI', a0)
        self.assertGreater(a0['G2'], 0)



class SpecificityGroupsFlow(IramuteqMethodsFlow):
    """0.9.6: grupos de palavras × modalidades e uma palavra em todas as modalidades (especificidades, com p)."""

    def test_group_and_word_tables(self):
        import lexical as L
        from unittest.mock import patch
        self.make_project()
        sp = self.run_method('especificidades', variable='grupo', minimum=2); r = sp['result']
        self.assertIn('counts', r)
        rows = L.group_specificities(r, 'escolar', ['aluno', 'professor', 'escola'])
        self.assertEqual({x['Modalidade'] for x in rows}, {'escola', 'saude', 'trabalho'})
        esc = next(x for x in rows if x['Modalidade'] == 'escola')
        self.assertEqual(esc['Situação'], 'sobrerrepresentado'); self.assertGreater(esc['Especificidade'], 2)
        self.assertTrue(all(x['Situação'] == 'sub-representado' for x in rows if x['Modalidade'] != 'escola'))
        one = L.spec_table(r, 'professor'); self.assertEqual(len(one), 3)
        # pela interface: botão em Resultados e tabela salva na execução
        res = self.w.results; self.w.go('results'); res.select_analysis(sp['id'])
        self.assertTrue(res.group_btn.isEnabled())
        with patch.object(type(res), '_spec_words', return_value=('escolar', ['aluno', 'professor', 'escola'])):
            res.group_test()
        self.assertEqual(len(r['groups']), 3); self.assertEqual(res.tabs.tabText(res.tabs.currentIndex()), 'Grupos de palavras (p)')
        with patch.object(type(res), '_spec_words', return_value=('escolar', ['aluno', 'professor'])):
            res.group_test()
        self.assertEqual(len(r['groups']), 3)  # mesmo nome: substitui
        self.assertIn('Grupos de palavras (p)', [t for t, _, _ in self.w.result_tables(sp)])
        chart = next(c for c in self.w.project.data['charts'] if c['analysis'] == sp['id'])
        self.w.editor.load(chart); self.w.go('charts'); self.w.charts_page.refresh(); self.w.charts_page.show_tables()
        self.assertEqual(res.tabs.tabText(res.tabs.currentIndex()), 'Listas por modalidade (p)')


if __name__ == '__main__':
    unittest.main()
