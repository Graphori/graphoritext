import unittest,time,tempfile
from pathlib import Path
from unittest.mock import patch
from sheet_ops import infer_pattern
import helpers

class PatternTests(unittest.TestCase):
    def test_numbers_ids_dates_repeat(self):
        cases=[(['2024','2025'],'auto',['2026','2027']),(['001','002'],'auto',['003','004']),(['ART-007','ART-009'],'auto',['ART-011','ART-013']),(['1,5','2,0'],'auto',['2,5','3,0']),(['01/01/2026','03/01/2026'],'auto',['05/01/2026','07/01/2026']),(['a','b'],'auto',['a','b']),(['10'],'auto',['10','10']),(['10'],'series',['11','12']),(['2024','2025'],'copy',['2024','2025'])]
        for seeds,mode,expected in cases:
            with self.subTest(seeds=seeds,mode=mode):
                fn=infer_pattern(seeds,mode);self.assertEqual([fn(i) for i in range(2)],expected)

class GridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        from app import MainWindow
        self.w=MainWindow(check_recovery=False);self.w.timer.stop()
        self.w.project.data.update(columns=['ID','Texto','Ano','Grupo'],rows=[{'ID':f'{i+1:03}','Texto':'texto integral '+str(i),'Ano':str(2024+i) if i<2 else '', 'Grupo':'A' if i%2==0 else 'B'} for i in range(6)])
        self.w.go('corpus');self.w.refresh();self.w.show();self.app.processEvents();self.p=self.w.pages['corpus'];self.view=self.p['table'];self.model=self.p['model'];self.proxy=self.p['proxy']
    def tearDown(self):
        while self.w.jobs:self.app.processEvents();time.sleep(.002)
        self.w.dirty=False;self.w.close()
    def select(self,top,bottom,left,right):
        from PySide6.QtCore import QItemSelection,QItemSelectionModel
        selection=QItemSelection(self.proxy.index(top,left),self.proxy.index(bottom,right))
        self.view.selectionModel().select(selection,QItemSelectionModel.ClearAndSelect);self.view.setCurrentIndex(self.proxy.index(top,left))
        # setCurrentIndex may clear selection; restore the complete block.
        self.view.selectionModel().select(selection,QItemSelectionModel.ClearAndSelect)
    def test_double_click_metadata(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QLineEdit
        index=self.proxy.index(0,2);pos=self.view.visualRect(index).center()
        QTest.mouseClick(self.view.viewport(),Qt.LeftButton,pos=pos);QTest.mouseDClick(self.view.viewport(),Qt.LeftButton,pos=pos);self.app.processEvents()
        editor=self.view.findChild(QLineEdit);self.assertIsNotNone(editor)
        editor.setText('2035');QTest.keyClick(editor,Qt.Key_Return);self.app.processEvents()
        self.assertEqual(self.w.project.data['rows'][0]['Ano'],'2035');self.w.undo_cells();self.assertEqual(self.w.project.data['rows'][0]['Ano'],'2024')
    def test_double_click_full_text_dialog(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QTextEdit,QDialog
        full='Texto integral com acentos. '*10000
        self.w.apply_cells([(0,'Texto',full)])
        index=self.proxy.index(0,1);pos=self.view.visualRect(index).center()
        def dialog_exec(dialog):
            editor=dialog.findChild(QTextEdit);self.assertEqual(editor.toPlainText(),full)
            editor.setPlainText(full+' final');return QDialog.Accepted
        with patch.object(QDialog,'exec',dialog_exec):
            QTest.mouseClick(self.view.viewport(),Qt.LeftButton,pos=pos);QTest.mouseDClick(self.view.viewport(),Qt.LeftButton,pos=pos)
        self.assertEqual(self.w.project.data['rows'][0]['Texto'],full+' final')
        self.assertLessEqual(len(self.model.index(0,1).data()),181)
    def test_real_handle_drag_and_undo(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        self.select(0,1,2,2);self.app.processEvents();handle=self.view.handle_rect().center()
        end=self.view.visualRect(self.proxy.index(5,2)).center()
        QTest.mousePress(self.view.viewport(),Qt.LeftButton,pos=handle);QTest.mouseMove(self.view.viewport(),end);QTest.mouseRelease(self.view.viewport(),Qt.LeftButton,pos=end);self.app.processEvents()
        self.assertEqual([r['Ano'] for r in self.w.project.data['rows']],['2024','2025','2026','2027','2028','2029'])
        self.w.undo_cells();self.assertEqual(self.w.project.data['rows'][2]['Ano'],'');self.w.redo_cells();self.assertEqual(self.w.project.data['rows'][5]['Ano'],'2029')
    def test_filtered_fill_maps_rows_and_blocks_duplicate_ids(self):
        self.p['search'].setText(' a');self.w.filter('corpus')
        self.assertEqual(self.proxy.rowCount(),3)
        self.w.apply_cells([(0,'Ano','10'),(2,'Ano','20')]);self.assertTrue(self.view.fill_down((0,1,2,2),2))
        self.assertEqual(self.w.project.data['rows'][4]['Ano'],'30');self.assertEqual(self.w.project.data['rows'][3]['Ano'],'')
        before=[r['ID'] for r in self.w.project.data['rows']]
        with patch('app.QMessageBox.warning') as warning:self.assertFalse(self.view.fill_down((0,0,0,0),2,'copy'));self.assertTrue(warning.called)
        self.assertEqual([r['ID'] for r in self.w.project.data['rows']],before)
    def test_copy_paste_clear_full_text_and_atomic_id_swap(self):
        from PySide6.QtWidgets import QApplication
        self.select(0,0,1,1);self.view.copy_cells();self.assertIn('texto integral 0',QApplication.clipboard().text())
        self.select(2,3,3,3);QApplication.clipboard().setText('Mesmo');self.view.paste_cells()
        self.assertEqual(self.w.project.data['rows'][2]['Grupo'],'Mesmo');self.assertEqual(self.w.project.data['rows'][3]['Grupo'],'Mesmo')
        self.view.clear_cells();self.assertEqual(self.w.project.data['rows'][2]['Grupo'],'');self.w.undo_cells();self.assertEqual(self.w.project.data['rows'][2]['Grupo'],'Mesmo')
        self.assertTrue(self.w.apply_cells([(0,'ID','002'),(1,'ID','001')]))
    def test_metadata_keeps_cache_text_invalidates_snapshot(self):
        helpers.prepare(self.w.project)
        self.w.project.summary();cache=self.w.project._lexical;self.w.execute_analysis(dict(selected={r['Palavra']:True for r in self.w.project.vocabulary()},minimum=1,top=12))
        snap=lambda:self.w.project.revision_rows(self.w.project.data['analyses'][0]['revision'])[0]['Texto'];before=snap()
        self.w.apply_cells([(0,'Ano','2030')]);self.assertIs(self.w.project._lexical,cache)
        self.w.apply_cells([(0,'Texto','novo texto')]);self.assertFalse(self.w.project.has_lexical());self.assertEqual(snap(),before);self.assertEqual(self.w.project.preparation_state()[0],'desatualizada')
        self.w.undo_cells();self.assertEqual(self.w.project.data['rows'][0]['Texto'],before)
    def test_structure_undo_after_cell_edit(self):
        self.w.add_sheet_row();self.assertEqual(len(self.w.project.data['rows']),7)
        self.w.apply_cells([(6,'Ano','2028')]);self.w.undo_cells();self.w.undo_cells();self.assertEqual(len(self.w.project.data['rows']),6)
        self.w.redo_cells();self.w.redo_cells();self.assertEqual(self.w.project.data['rows'][6]['Ano'],'2028')

if __name__=='__main__':unittest.main()
