"""Grade de células com clipboard, atalhos e alça de preenchimento."""
import csv
from io import StringIO
from PySide6.QtCore import Qt,QRect,QPoint,QTimer
from PySide6.QtGui import QPainter,QPen,QColor,QKeySequence
from PySide6.QtWidgets import QTableView,QApplication,QMenu,QMessageBox
from sheet_ops import infer_pattern

class SheetView(QTableView):
    def __init__(self,window,key):
        super().__init__();self.window=window;self.key=key;self.drag_seed=None;self.drag_end=None
        self.setMouseTracking(True);self.setAutoScroll(True);self.setAutoScrollMargin(30)
        self.scroll_timer=QTimer(self);self.scroll_timer.setInterval(60);self.scroll_timer.timeout.connect(self.auto_scroll_fill)
        self.fill_pointer=None
    def bounds(self):
        if not self.selectionModel():return None
        ranges=self.selectionModel().selection()
        if not ranges:return None
        return min(r.top() for r in ranges),max(r.bottom() for r in ranges),min(r.left() for r in ranges),max(r.right() for r in ranges)
    def rectangle_selected(self,bounds):
        if not bounds:return False
        top,bottom,left,right=bounds
        return sum((r.bottom()-r.top()+1)*(r.right()-r.left()+1) for r in self.selectionModel().selection())==(bottom-top+1)*(right-left+1)
    def handle_rect(self):
        bounds=self.bounds()
        if self.key!='corpus' or not self.rectangle_selected(bounds):return QRect()
        top,bottom,left,right=bounds;rect=self.visualRect(self.model().index(bottom,right))
        return QRect(rect.right()-4,rect.bottom()-4,9,9)
    def paintEvent(self,event):
        super().paintEvent(event)
        painter=QPainter(self.viewport());handle=self.handle_rect()
        if not handle.isNull():painter.fillRect(handle,QColor('#168a9b'))
        if self.drag_seed and self.drag_end is not None:
            top,bottom,left,right=self.drag_seed
            a=self.visualRect(self.model().index(top,left));b=self.visualRect(self.model().index(self.drag_end,right))
            painter.setPen(QPen(QColor('#168a9b'),2,Qt.DashLine));painter.drawRect(a.united(b))
        painter.end()
    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton and self.handle_rect().contains(event.position().toPoint()):
            self.drag_seed=self.bounds();self.drag_end=self.drag_seed[1];self.fill_pointer=event.position().toPoint();event.accept();return
        super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        pos=event.position().toPoint()
        if self.drag_seed:
            self.fill_pointer=pos;self.scroll_timer.start();self.update_fill_target(pos);event.accept();return
        self.viewport().setCursor(Qt.CrossCursor if self.handle_rect().contains(pos) else Qt.ArrowCursor)
        super().mouseMoveEvent(event)
    def update_fill_target(self,pos):
        pos=QPoint(max(1,min(pos.x(),self.viewport().width()-2)),max(1,min(pos.y(),self.viewport().height()-2)))
        index=self.indexAt(pos)
        if index.isValid():self.drag_end=max(self.drag_seed[1],index.row());self.viewport().update()
    def auto_scroll_fill(self):
        if not self.drag_seed or not self.fill_pointer:return
        pos=self.fill_pointer;height=self.viewport().height()
        if pos.y()>height-30:self.verticalScrollBar().setValue(self.verticalScrollBar().value()+1)
        self.update_fill_target(pos)
    def mouseReleaseEvent(self,event):
        if self.drag_seed:
            seed=self.drag_seed;end=self.drag_end;self.drag_seed=None;self.drag_end=None;self.scroll_timer.stop()
            mode='copy' if event.modifiers() & Qt.ControlModifier else self.window.fill_mode.currentData()
            self.fill_down(seed,end,mode);self.viewport().update();event.accept();return
        super().mouseReleaseEvent(event)
    def mouseDoubleClickEvent(self,event):
        index=self.indexAt(event.position().toPoint())
        if self.key=='corpus' and index.isValid() and self.source_model().columns[index.column()]=='Texto':
            self.setCurrentIndex(index);self.window.edit_text(index);event.accept();return
        super().mouseDoubleClickEvent(event)
    def source_model(self):return self.model().sourceModel()
    def source_index(self,index):return self.model().mapToSource(index)
    def fill_down(self,seed,end,mode='auto'):
        if self.key!='corpus' or not seed:return False
        top,bottom,left,right=seed
        if end is None or end<=bottom:return False
        end=min(end,self.model().rowCount()-1);changes=[];m=self.source_model()
        for col in range(left,right+1):
            values=[m.rows[self.source_index(self.model().index(row,col)).row()].get(m.columns[col],'') for row in range(top,bottom+1)]
            pattern=infer_pattern(values,mode)
            for row in range(bottom+1,end+1):changes.append((self.source_index(self.model().index(row,col)).row(),m.columns[col],pattern(row-bottom-1)))
        return self.window.apply_cells(changes,'Preencher por arraste')
    def copy_cells(self,cut=False):
        bounds=self.bounds()
        if not self.rectangle_selected(bounds):
            QMessageBox.information(self,'Seleção','Selecione um bloco retangular contínuo para copiar.');return
        top,bottom,left,right=bounds;m=self.source_model();out=StringIO();writer=csv.writer(out,delimiter='\t',lineterminator='\n');changes=[]
        for row in range(top,bottom+1):
            vals=[]
            for col in range(left,right+1):
                src=self.source_index(self.model().index(row,col));name=m.columns[col];vals.append(m.rows[src.row()].get(name,''));changes.append((src.row(),name,''))
            writer.writerow(vals)
        # Se recortar falhar na validação, preserva tanto os dados quanto o clipboard.
        if cut and (self.key!='corpus' or not self.window.apply_cells(changes,'Recortar células')):return
        QApplication.clipboard().setText(out.getvalue())
    def paste_cells(self):
        if self.key!='corpus':return
        current=self.currentIndex()
        if not current.isValid():return
        try:values=list(csv.reader(StringIO(QApplication.clipboard().text()),delimiter='\t'))
        except csv.Error as exc:QMessageBox.warning(self,'Colar',str(exc));return
        if not values:return
        width=len(values[0])
        if any(len(r)!=width for r in values):QMessageBox.warning(self,'Colar','O conteúdo deve formar um bloco retangular.');return
        bounds=self.bounds()
        if len(values)==1 and width==1 and self.rectangle_selected(bounds):
            top,bottom,left,right=bounds;values=[[values[0][0]]*(right-left+1) for _ in range(bottom-top+1)]
        else:top=current.row();left=current.column()
        if top+len(values)>self.model().rowCount() or left+len(values[0])>self.model().columnCount():
            QMessageBox.warning(self,'Colar','O bloco excede a tabela. Adicione linhas ou variáveis antes de colar.');return
        m=self.source_model();changes=[]
        for r,row in enumerate(values):
            for c,val in enumerate(row):
                src=self.source_index(self.model().index(top+r,left+c));changes.append((src.row(),m.columns[src.column()],val))
        self.window.apply_cells(changes,'Colar células')
    def clear_cells(self):
        if self.key!='corpus':return
        m=self.source_model();self.window.apply_cells([(self.source_index(i).row(),m.columns[i.column()],'') for i in self.selectedIndexes()],'Limpar células')
    def keyPressEvent(self,event):
        if event.matches(QKeySequence.Copy):self.copy_cells();return
        if event.matches(QKeySequence.Cut):self.copy_cells(True);return
        if event.matches(QKeySequence.Paste):self.paste_cells();return
        if self.key=='corpus':
            if event.matches(QKeySequence.Undo):self.window.undo_cells();return
            if event.matches(QKeySequence.Redo):self.window.redo_cells();return
            if event.key()==Qt.Key_Delete:self.clear_cells();return
            if event.key()==Qt.Key_F2 and self.currentIndex().isValid():
                if self.source_model().columns[self.currentIndex().column()]=='Texto':self.window.edit_text(self.currentIndex())
                else:self.edit(self.currentIndex())
                return
        super().keyPressEvent(event)
    def contextMenuEvent(self,event):
        menu=QMenu(self);menu.addAction('Copiar\tCtrl+C',self.copy_cells)
        if self.key=='corpus':
            menu.addAction('Recortar\tCtrl+X',lambda:self.copy_cells(True));menu.addAction('Colar\tCtrl+V',self.paste_cells);menu.addAction('Limpar\tDelete',self.clear_cells)
            menu.addSeparator();menu.addAction('Desfazer\tCtrl+Z',self.window.undo_cells);menu.addAction('Refazer\tCtrl+Y',self.window.redo_cells)
            menu.addSeparator();menu.addAction('Adicionar linha',self.window.add_sheet_row);menu.addAction('Adicionar variável',self.window.add_sheet_column);menu.addAction('Excluir linhas selecionadas',self.window.delete_sheet_rows);menu.addAction('Excluir variável atual',self.window.delete_sheet_column)
        menu.addAction('Selecionar tudo\tCtrl+A',self.selectAll);menu.exec(event.globalPos())
