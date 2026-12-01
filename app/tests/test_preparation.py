import unittest,tempfile,time
from pathlib import Path
from unittest.mock import patch
from core import Project
from preparation import scan_compounds,apply_compounds,is_functional
import helpers

class PreparationTests(unittest.TestCase):
    def test_full_scan_compound_connectors_and_longest(self):
        original=[dict(ID='LIV_081',Texto='Saúde da família. saúde da família! SAÚDE DA FAMÍLIA ampliada. não de saúde.')]
        result=scan_compounds(original)
        self.assertTrue(any(r['Termo']=='saúde da família' and r['Ocorrências']==3 for r in result['candidates']))
        prepared=apply_compounds(original,['saúde da família','saúde da família ampliada'])
        self.assertEqual(prepared['rows'][0]['Texto'],'saúde_da_família. saúde_da_família! saúde_da_família_ampliada. não de saúde.')
        self.assertEqual(prepared['rows'][0]['ID'],'LIV_081');self.assertIn('SAÚDE DA',original[0]['Texto'])
        self.assertFalse(is_functional('não'));self.assertFalse(is_functional('saúde_da_família'));self.assertTrue(is_functional('de'))
    def test_punctuation_boundaries_manual_rare_and_save(self):
        rows=[dict(ID='001',Texto='Saúde, da família; retorno ao trabalho. retorno ao\ntrabalho.')]
        applied=apply_compounds(rows,['saúde da família','retorno ao trabalho'])
        self.assertEqual(applied['replacements'][0]['Ocorrências'],0);self.assertEqual(applied['replacements'][1]['Ocorrências'],2)
        p=Project();p.data['rows']=rows;helpers.prepare(p,['retorno ao trabalho'])
        self.assertIn('retorno_ao_trabalho',[r['Palavra'] for r in p.vocabulary()])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'p.graphoritext';p.save(path);q=Project.load(path);self.assertEqual(q.effective_rows(),p.effective_rows())
        p.data['rows'][0]['Texto']+=' novo';p.touch(True);self.assertIs(p.effective_rows(),rows);self.assertFalse(p.has_lexical());self.assertEqual(p.preparation_state()[0],'desatualizada')

class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        from app import MainWindow
        self.w=MainWindow(check_recovery=False);self.w.timer.stop();self.w.example()
    def drain(self):
        start=time.monotonic()
        while self.w.jobs and time.monotonic()-start<30:self.app.processEvents();time.sleep(.002)
        self.assertFalse(self.w.jobs)
    def tearDown(self):
        self.drain();self.w.dirty=False;self.w.close()
    def test_order_review_functional_choice_and_run_isolation(self):
        from page_analise import TermSelectionDialog
        from PySide6.QtCore import Qt
        with patch('app.QMessageBox.information'):self.w.analyze()
        self.assertEqual(self.w.page_key(),'compounds');self.assertFalse(self.w.project.data['analyses'])
        page=self.w.compounds;page.manual.setText('retorno ao trabalho');page.add();page.scan();self.drain();page.prepare();self.drain();self.w.normalization.detect();self.drain()
        p=self.w.project;self.assertIn('retorno_ao_trabalho',p.effective_rows()[0]['Texto']);self.assertIn('retorno ao trabalho',p.data['rows'][0]['Texto'])
        p.summary();dialog=TermSelectionDialog(self.w);first=dialog.configuration();self.assertFalse(first['selected']['de']) if 'de' in first['selected'] else None
        self.assertFalse(first['selected']['da']);self.assertTrue(first['selected']['retorno_ao_trabalho'])
        model,proxy=dialog.panels[1];idx=next(i for i,r in enumerate(model.rows) if r['Palavra']=='da');model.setData(model.index(idx,0),Qt.Checked,Qt.CheckStateRole)
        second=dialog.configuration();self.w.execute_analysis(second);self.assertTrue(p.data['analyses'][0]['selected']['da'])
        other=TermSelectionDialog(self.w);self.assertFalse(other.configuration()['selected']['da']);self.assertEqual(p.data['selected'],{})
        self.w.execute_analysis(other.configuration());self.assertTrue(p.data['analyses'][0]['selected']['da']);self.assertNotIn('da',p.data['analyses'][1]['selected'])
        snapshot=p.revision_rows(p.data['analyses'][0]['revision']);self.w.apply_cells([(0,'ID','ID-preservado')]);self.assertEqual(p.effective_rows()[0]['ID'],'ID-preservado');self.assertNotEqual(snapshot[0]['ID'],'ID-preservado')
        self.w.apply_cells([(0,'Texto','novo texto')]);self.assertEqual(p.preparation_state()[0],'desatualizada');self.assertFalse(p.ready_for_analysis())
        self.assertEqual(len(p.data['analyses']),2);self.assertIn('retorno_ao_trabalho',p.revision_rows(p.data['analyses'][0]['revision'])[0]['Texto'])
        dialog.deleteLater();other.deleteLater()


class SimilarityFallbackTests(unittest.TestCase):
    def test_numpy_and_pure_python_agree(self):
        import sys, random, normalization as N
        random.seed(7); base = ['saúde', 'família', 'cuidado', 'paciente', 'transplante', 'enfermagem', 'hospital', 'tratamento']
        F = {w: 20 for w in base}
        for w in base:
            for _ in range(6):
                l = list(w); i = random.randrange(len(l)); l[i] = random.choice('aeiourstçã'); F.setdefault(''.join(l), random.choice((1, 2)))
        fast = list(N._similar_frequent(F, 5, 2, 0.85))
        with patch.dict(sys.modules, {'numpy': None}):
            slow = list(N._similar_frequent(F, 5, 2, 0.85))
        self.assertTrue(fast); self.assertEqual(fast, slow)
