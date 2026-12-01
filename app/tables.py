"""Tabelas virtuais: renderizam apenas células visíveis e prévias limitadas.

TableModel/TableProxy: tabelas comuns (corpus, vocabulário, logs…).
PagedModel: listas potencialmente enormes (candidatos a composto, sugestões de
normalização). Filtro e ordenação são feitos em Python sobre a lista completa
(ordenação nativa por chave, sem chamadas por comparação) e a grade mostra
uma página por vez. As marcações ficam nos próprios registros: sobrevivem a
filtros, ordenações, trocas de página e de aba.
"""
from PySide6.QtCore import Qt, QAbstractTableModel, QSortFilterProxyModel, QModelIndex, Signal

PREVIEW_LIMIT = 180


def preview(text, limit=PREVIEW_LIMIT):
    text = str(text)
    short = ' '.join(text[:limit].split())  # não percorre o texto inteiro
    return short + ('…' if len(text) > limit else '')


def _display(v):
    if v is None:
        return ''
    if isinstance(v, float):
        return f'{v:.3f}'.rstrip('0').rstrip('.')
    return str(v)


class TableModel(QAbstractTableModel):
    def __init__(self, columns, rows, key, on_check=None, parent=None, on_edit=None, check_column=None, editable=()):
        super().__init__(parent)
        self.columns = columns; self.rows = rows; self.key = key; self.on_check = on_check; self.on_edit = on_edit
        self.check_column = check_column or ('Confirmado' if key == 'compounds' else 'Selecionada' if key == 'analysis_terms' else None)
        self.editable = set(editable)
        self.search_rows = [self._search(row) for row in rows]

    def _search(self, row):
        return ' '.join(preview(row.get(c, '')) if c == 'Texto' else str(row.get(c, '')) for c in self.columns if c != self.check_column).casefold()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        c = self.columns[index.column()]; v = self.rows[index.row()].get(c, '')
        if c == self.check_column:
            if role == Qt.CheckStateRole:
                return Qt.Checked if v else Qt.Unchecked
            if role == Qt.DisplayRole:
                return ''
        if role == Qt.EditRole:
            return _display(v)
        if role == Qt.DisplayRole:
            return preview(v) if c == 'Texto' else _display(v)
        if role == Qt.UserRole:
            return index.row()
        if role == Qt.ToolTipRole:
            return 'Prévia de até 180 caracteres. Duplo clique abre o texto integral.' if c == 'Texto' else _display(v)[:300]
        if role == Qt.TextAlignmentRole and isinstance(v, (int, float)) and not isinstance(v, bool):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def update_search(self, row):
        self.search_rows[row] = self._search(self.rows[row])

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            return self.columns[section]
        return section + 1

    def flags(self, index):
        flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if not index.isValid():
            return flags
        c = self.columns[index.column()]
        if self.key == 'corpus' and c != 'Texto':
            flags |= Qt.ItemIsEditable
        if c in self.editable:
            flags |= Qt.ItemIsEditable
        if c == self.check_column:
            flags |= Qt.ItemIsUserCheckable
        return flags

    def setData(self, index, value, role=Qt.EditRole):
        c = self.columns[index.column()]
        if role == Qt.EditRole and self.key == 'corpus' and self.on_edit:
            return self.on_edit([(index.row(), c, str(value))], 'Editar célula')
        if role == Qt.EditRole and c in self.editable:
            if self.on_edit and not self.on_edit(self.rows[index.row()], c, str(value)):
                return False
            self.rows[index.row()][c] = str(value); self.update_search(index.row())
            self.dataChanged.emit(index, index); return True
        if role != Qt.CheckStateRole or c != self.check_column:
            return False
        if getattr(self, 'check_guard', None) and not self.check_guard():
            return False
        state = value == Qt.Checked or value == Qt.Checked.value
        self.rows[index.row()][self.check_column] = state
        if self.on_check:
            self.on_check(self.rows[index.row()].get('Palavra', self.rows[index.row()].get('Termo')), state)
        self.dataChanged.emit(index, index, [Qt.CheckStateRole]); return True


class TableProxy(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent); self.query = ''; self.setDynamicSortFilter(False)

    def set_query(self, query):
        self.query = query.casefold(); self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        return self.query in self.sourceModel().search_rows[row]

    def lessThan(self, left, right):
        m = self.sourceModel(); c = m.columns[left.column()]
        a = m.rows[left.row()].get(c, ''); b = m.rows[right.row()].get(c, '')
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return a < b
        if c == 'Texto':
            return preview(a).casefold() < preview(b).casefold()
        return str(a).casefold() < str(b).casefold()


class PagedModel(QAbstractTableModel):
    """Modelo paginado sobre uma lista completa de dicionários."""
    pageChanged = Signal()

    def __init__(self, columns, rows, check_column=None, check_values=(True, False), editable=(), on_change=None, page_size=500, parent=None):
        super().__init__(parent)
        self.columns = columns; self.all = rows; self.check_column = check_column; self.check_values = check_values
        self.editable = set(editable); self.on_change = on_change; self.page_size = page_size
        self.view = list(range(len(rows))); self.page = 0
        self.query = ''; self.predicate = None; self.sort_col = None; self.sort_desc = False

    def search_index(self):
        """Texto de busca por registro, calculado uma vez e atualizado por edição."""
        if getattr(self, '_index', None) is None or len(self._index) != len(self.all) or self._index_src is not self.all:
            cols = [c for c in self.columns if c != self.check_column]
            self._index = [' '.join(_display(r.get(c, '')) for c in cols).casefold() for r in self.all]; self._index_src = self.all
        return self._index

    def reindex(self, record):
        if getattr(self, '_index', None) is not None and self._index_src is self.all:
            cols = [c for c in self.columns if c != self.check_column]
            for i in self.view:
                if self.all[i] is record:
                    self._index[i] = ' '.join(_display(record.get(c, '')) for c in cols).casefold(); break

    def set_rows(self, rows):
        self.beginResetModel(); self._index = None; self.all = rows; self._recompute(); self.endResetModel(); self.pageChanged.emit()

    def set_filter(self, query=None, predicate=None):
        if query is not None:
            self.query = query.casefold()
        self.predicate = predicate
        self.beginResetModel(); self.page = 0; self._recompute(); self.endResetModel(); self.pageChanged.emit()

    def _recompute(self):
        q = self.query; pred = self.predicate
        if q:
            idx = [i for i, t in enumerate(self.search_index()) if q in t]
        else:
            idx = range(len(self.all))
        idx = [i for i in idx if pred is None or pred(self.all[i])]
        if self.sort_col is not None:
            c = self.sort_col

            def key(i):
                v = self.all[i].get(c, '')
                return (0, v, '') if isinstance(v, (int, float)) and not isinstance(v, bool) else (1, 0, _display(v).casefold())
            idx.sort(key=key, reverse=self.sort_desc)
        self.view = idx
        self.page = min(self.page, max(0, self.pages() - 1))

    def sort(self, column, order=Qt.AscendingOrder):
        self.beginResetModel()
        self.sort_col = self.columns[column] if column >= 0 else None
        self.sort_desc = order == Qt.DescendingOrder
        self._recompute(); self.endResetModel(); self.pageChanged.emit()

    def pages(self):
        return max(1, -(-len(self.view) // self.page_size))

    def set_page(self, page):
        page = max(0, min(page, self.pages() - 1))
        if page != self.page:
            self.beginResetModel(); self.page = page; self.endResetModel(); self.pageChanged.emit()

    def visible_records(self):
        return [self.all[i] for i in self.view]

    def page_records(self):
        s = self.page * self.page_size
        return [self.all[i] for i in self.view[s:s + self.page_size]]

    def record(self, row):
        return self.all[self.view[self.page * self.page_size + row]]

    def rowCount(self, parent=QModelIndex()):
        if parent.isValid():
            return 0
        return max(0, min(self.page_size, len(self.view) - self.page * self.page_size))

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        return self.columns[section] if orientation == Qt.Horizontal else self.page * self.page_size + section + 1

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        r = self.record(index.row()); c = self.columns[index.column()]; v = r.get(c, '')
        if c == self.check_column:
            if role == Qt.CheckStateRole:
                return Qt.Checked if v == self.check_values[0] else Qt.Unchecked
            if role == Qt.DisplayRole:
                return '' if isinstance(v, bool) else _display(v)
        if role in (Qt.DisplayRole, Qt.EditRole):
            return _display(v)
        if role == Qt.ToolTipRole:
            return _display(v)[:400]
        if role == Qt.TextAlignmentRole and isinstance(v, (int, float)) and not isinstance(v, bool):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def flags(self, index):
        f = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if index.isValid():
            c = self.columns[index.column()]
            if c == self.check_column:
                f |= Qt.ItemIsUserCheckable
            if c in self.editable:
                f |= Qt.ItemIsEditable
        return f

    def setData(self, index, value, role=Qt.EditRole):
        r = self.record(index.row()); c = self.columns[index.column()]
        if role == Qt.CheckStateRole and c == self.check_column:
            new = self.check_values[0] if (value == Qt.Checked or value == Qt.Checked.value) else self.check_values[1]
            if self.on_change and self.on_change(r, c, new, r.get(c)) is False:
                return False
            r[c] = new
        elif role == Qt.EditRole and c in self.editable:
            if self.on_change and self.on_change(r, c, str(value), r.get(c)) is False:
                return False
            r[c] = str(value)
        else:
            return False
        self.reindex(r)
        self.dataChanged.emit(index.siblingAtColumn(0), index.siblingAtColumn(len(self.columns) - 1)); return True

    def refresh_page(self):
        if self.rowCount():
            self.dataChanged.emit(self.index(0, 0), self.index(self.rowCount() - 1, len(self.columns) - 1))
