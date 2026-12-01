import unittest
import tempfile
import csv
import time
from pathlib import Path
from unittest.mock import patch
from core import Project, tokens, export_table, import_corpus
import helpers

class DataTests(unittest.TestCase):
    def test_frequency_unicode(self):
        p=Project(); p.data['rows']=[{'ID':'1','Texto':'Saúde saúde! família 2026'},{'ID':'2','Texto':'saúde'}]
        self.assertEqual(p.vocabulary()[0]['Frequência'],3)
        self.assertEqual(p.vocabulary()[0]['Textos'],2)
        self.assertIn('saúde',tokens('sau\u0301de'))
    def test_roundtrip_exports(self):
        with tempfile.TemporaryDirectory() as d:
            rows=[{'ID':'001','Texto':('Ação; apoio\nsegunda linha '*3000),'Grupo':'=1+1'}]
            for suffix in ['csv','txt','xlsx']:
                path=Path(d)/('data.'+suffix)
                sample=rows if suffix!='xlsx' else [dict(rows[0],Texto='Ação; apoio\nsegunda linha')]
                export_table(path,['ID','Texto','Grupo'],sample)
                cols,result=import_corpus(path)
                self.assertEqual(result,sample)
    def test_xlsx_overflow_no_truncation(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):export_table(Path(d)/'a.xlsx',['Texto'],[{'Texto':'a'*32768}])
    def test_ids_case_gaps_missing_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'a.txt'
            path.write_text('**** *ID_LIV-004 *grupo_a\ntexto A\n**** *id_ART_078 *grupo_b\ntexto B',encoding='utf-8')
            cols,rows=import_corpus(path)
            self.assertEqual([r['ID'] for r in rows],['LIV-004','ART_078'])
            self.assertEqual(rows[0]['Texto'],'texto A\n')
            for body in ['**** *id_001\nx\n**** *id_001\ny','**** *id_001\nx\n**** *grupo_a\ny']:
                path.write_text(body,encoding='utf-8')
                with self.assertRaises(ValueError):import_corpus(path)
    def test_project_selection_and_iramuteq(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'corpus.txt'; path.write_text('**** *id_001 *grupo_a\nTexto um.\n**** *id_002 *grupo_b\nTexto dois.',encoding='utf-8')
            cols,rows=import_corpus(path)
            self.assertEqual(rows[1]['grupo'],'b')
            p=Project(); p.data.update(columns=cols,rows=rows); p.data['selected']['texto']=False
            p.save(Path(d)/'a.graphoritext'); q=Project.load(Path(d)/'a.graphoritext')
            self.assertNotIn('Selecionada',q.vocabulary()[0])

class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        from app import MainWindow
        self.w=MainWindow(check_recovery=False); self.w.recovery=Path(tempfile.gettempdir())/'graphoritext-test-recovery'; self.w.example(); self.w.project.summary()
    def drain(self):
        deadline=time.monotonic()+30
        while self.w.jobs and time.monotonic()<deadline:
            self.app.processEvents();time.sleep(.005)
        self.assertFalse(self.w.jobs)
    def tearDown(self):
        self.drain();self.w.dirty=False; self.w.close()
    def test_gated_vectors_multi_edit_save_restore(self):
        from PySide6.QtWidgets import QMessageBox,QGraphicsItem
        from PySide6.QtGui import QColor
        helpers.prepare(self.w.project)
        self.w.execute_analysis(dict(selected={r['Palavra']:True for r in self.w.project.vocabulary()},minimum=1,top=12)); e=self.w.editor
        self.assertFalse(e.items[0].flags() & QGraphicsItem.ItemIsMovable)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.No):e.enable()
        self.assertFalse(e.enabled)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):e.enable()
        original=e.snapshot(); self.assertEqual(e.elements[0]['role'],'background'); self.assertFalse(e.items[0].flags() & QGraphicsItem.ItemIsSelectable)
        e.items[1].setSelected(True); e.items[2].setSelected(True)
        with patch('editor.QColorDialog.getColor',return_value=QColor('#ff0000')):e.color()
        self.assertEqual(e.chart['edited'][1]['color'],'#ff0000'); self.assertEqual(e.chart['edited'][2]['color'],'#ff0000')
        self.assertEqual(e.chart['original'],original); e.undo_edit(); self.assertEqual(e.snapshot(),original); e.redo_edit(); self.assertTrue(e.chart['manual_edit'])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'p.graphoritext'; self.w.project.save(path); p=Project.load(path); self.assertTrue(p.data['charts'][0]['manual_edit'])
            e.svg(str(Path(d)/'chart.svg'))
            from xml.etree.ElementTree import parse
            self.assertEqual(len(parse(Path(d)/'chart.svg').getroot().findall('{http://www.w3.org/2000/svg}g')),len(e.items))
        e.restore(); self.assertEqual(e.snapshot(),original)
    def test_selection_survives_filters_and_table_scope(self):
        self.w.go('vocab');p=self.w.pages['vocab'];p['search'].setText('trabalho');self.w.filter('vocab')
        p['search'].setText('');self.w.filter('vocab');self.w.refresh()
        self.assertEqual(self.w.project.data['selected'],{})
        with tempfile.TemporaryDirectory() as d:
            p=self.w.pages['vocab'];p['search'].setText('trabalho');self.w.filter('vocab');p['scope'].setCurrentIndex(1)
            path=Path(d)/'vocab.csv'
            with patch('ui_common.QFileDialog.getSaveFileName',return_value=(str(path),'CSV')):self.w.export('vocab')
            self.drain()
            with path.open(encoding='utf-8-sig') as f:rows=list(csv.DictReader(f,delimiter=';'))
            self.assertEqual(len(rows),1);self.assertEqual(rows[0]['Palavra'],'trabalho');self.assertNotIn('Selecionada',rows[0])
    def test_preview_readonly_source_order_and_full_export(self):
        from PySide6.QtCore import Qt
        long='á'*800000
        rows=[{'ID':'079','Texto':long},{'ID':'003','Texto':'curto'},{'ID':'020','Texto':'outra linha'}]
        self.w.project.data.update(columns=['ID','Texto'],rows=rows);self.w.project.invalidate_corpus();self.w.go('corpus');self.w.refresh()
        p=self.w.pages['corpus'];model=p['model'];proxy=p['proxy']
        self.assertEqual(proxy.index(0,0).data(),'079')
        self.assertLessEqual(len(model.index(0,1).data()),181)
        self.assertFalse(model.flags(model.index(0,1)) & Qt.ItemIsEditable)
        proxy.sort(0,Qt.AscendingOrder);self.assertEqual(proxy.index(0,0).data(),'003')
        p['table'].selectRow(2);p['scope'].setCurrentIndex(2)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'out.txt'
            with patch('ui_common.QFileDialog.getSaveFileName',return_value=(str(path),'TXT')):self.w.export('corpus')
            self.drain();cols,exported=import_corpus(path)
            self.assertEqual(exported,[{k:rows[0][k] for k in ('ID','Texto')}])
    def test_lexical_cache_survives_navigation_and_selection(self):
        from unittest.mock import patch
        original=self.w.project._lexical
        with patch('core.lexical_summary',side_effect=AssertionError('Cache não reutilizado')),patch('app.lexical_summary',side_effect=AssertionError('Cache não reutilizado')):
            self.w.go('vocab');self.w.go('stats');self.w.go('corpus');self.w.go('vocab')
            self.w.project.stats();self.w.project.vocabulary()
        self.assertIs(self.w.project._lexical,original)
    def test_background_import_and_count(self):
        from PySide6.QtCore import QTimer
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'large.txt';path.write_text('**** *id_081 *grupo_a\n'+'palavra saúde '*150000,encoding='utf-8')
            self.w.project=Project();self.w.refresh()
            with patch('app.QFileDialog.getOpenFileName',return_value=(str(path),'TXT')):self.w.import_data()
            self.drain();self.assertEqual(self.w.project.data['rows'][0]['ID'],'081')
            pulses=[];timer=QTimer();timer.timeout.connect(lambda:pulses.append(1));timer.start(10)
            self.w.go('vocab');self.drain();timer.stop()
            self.assertTrue(pulses);self.assertTrue(self.w.project.has_lexical())
            self.assertEqual(self.w.project.vocabulary()[0]['Frequência'],150000)

if __name__=='__main__':unittest.main()
