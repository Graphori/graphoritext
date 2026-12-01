"""Importação de planilhas editadas fora do programa (XLSX, CSV, TXT).

Fluxo comum a todas as telas: exportar → editar no Excel/LibreOffice/Google Planilhas → importar.
Nada é aplicado sem a prévia: o pesquisador vê cada alteração, o que não foi encontrado e o que
é inválido, e só então confirma. Colunas são reconhecidas sem depender de maiúsculas, acentos,
espaços ou sublinhados; a aba "Leia-me" das exportações do GraphoriText é ignorada.
"""
import csv
import io
import re
import unicodedata
from pathlib import Path

FILE_FILTER = 'Planilhas (*.xlsx *.xlsm *.csv *.tsv *.txt);;Excel (*.xlsx *.xlsm);;CSV (*.csv *.tsv *.txt)'


def norm_key(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]', '', s)


def cell_text(v):
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, bool):
        return 'Sim' if v else 'Não'
    return str(v).strip()


def read_table(path):
    """Devolve (colunas, linhas) da primeira aba útil. Linhas são dicionários de texto."""
    path = Path(path); ext = path.suffix.lower()
    if ext in ('.xlsx', '.xlsm'):
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        sheets = [ws for ws in wb.worksheets if norm_key(ws.title) not in ('leiame', 'readme', 'sobre')] or wb.worksheets
        data = [[cell_text(v) for v in row] for row in sheets[0].iter_rows(values_only=True)]
        wb.close()
    else:
        raw = path.read_bytes()
        for enc in ('utf-8-sig', 'cp1252', 'latin-1'):
            try:
                text = raw.decode(enc); break
            except UnicodeDecodeError:
                continue
        first = next((l for l in text.splitlines() if l.strip()), '')
        delim = max(['\t', ';', ',', '|'], key=lambda d: first.count(d)) if first else ','
        data = [[cell_text(v) for v in row] for row in csv.reader(io.StringIO(text), delimiter=delim)]
    data = [r for r in data if any(c for c in r)]
    if not data:
        return [], []
    header = [h or f'Coluna {i + 1}' for i, h in enumerate(data[0])]
    rows = [{header[i]: (r[i] if i < len(r) else '') for i in range(len(header))} for r in data[1:]]
    # Textos longos exportados em XLSX como "Texto (parte 2)", "(parte 3)"… voltam a ser uma coluna só.
    parts = {}
    for h in header:
        m = re.fullmatch(r'(.+?) \(parte (\d+)\)', h)
        if m and m.group(1) in header:
            parts.setdefault(m.group(1), []).append((int(m.group(2)), h))
    for base, cont in parts.items():
        cont.sort()
        for r in rows:
            r[base] = r.get(base, '') + ''.join(r.pop(h, '') for _, h in cont)
        header = [h for h in header if h not in {c for _, c in cont}]
    return header, rows


def find_col(columns, *aliases):
    keys = {norm_key(c): c for c in columns}
    for a in aliases:
        if norm_key(a) in keys:
            return keys[norm_key(a)]
    return None


TRUE = {'sim', 's', 'true', 'verdadeiro', 'v', '1', 'x', 'yes', 'y', 'ok', 'marcado', 'marcada', 'selecionado', 'selecionada'}
FALSE = {'nao', 'n', 'false', 'falso', 'f', '0', 'no', 'desmarcado', 'desmarcada', ''}


def parse_bool(v):
    k = norm_key(v)
    if v in ('✓', '✔', '☑'):
        return True
    if k in TRUE:
        return True
    if k in FALSE:
        return False
    return None


def parse_choice(v, mapping):
    """``mapping``: valor canônico → sinônimos. Devolve o canônico ou None."""
    k = norm_key(v)
    for canon, syns in mapping.items():
        if k == norm_key(canon) or k in {norm_key(s) for s in syns}:
            return canon
    return None


COMPOUND_DECISIONS = {'Confirmado': ['confirmar', 'confirmada', 'sim', 'aceito', 'aceita', 'aprovado', 'x', '1', 'true', 'verdadeiro'],
                      'Rejeitado': ['rejeitar', 'rejeitada', 'nao', 'recusado', 'recusar', 'descartado', 'descartar', '0', 'false', 'falso'],
                      'Pendente': ['', 'pendente', 'talvez', 'duvida', 'revisar']}
NORM_DECISIONS = {'Aplicar': ['aplicado', 'aplicada', 'sim', 'corrigir', 'corrigido', 'aceitar', 'aceito', 'x', '1', 'true'],
                  'Manter': ['mantido', 'mantida', 'nao', 'ignorar', 'ignorado', 'rejeitar', 'rejeitado', '0', 'false'],
                  'Pendente': ['', 'pendente', 'talvez', 'duvida', 'revisar']}


def same_id(a, b):
    """IDs iguais, tolerando zeros à esquerda perdidos pelo Excel (001 → 1)."""
    a, b = str(a).strip(), str(b).strip()
    if a == b:
        return True
    return a.isdigit() and b.isdigit() and int(a) == int(b)


def id_index(ids):
    exact = {str(i).strip(): i for i in ids}
    numeric = {}
    for i in ids:
        s = str(i).strip()
        if s.isdigit():
            numeric.setdefault(int(s), i)

    def lookup(v):
        s = str(v).strip()
        if s in exact:
            return exact[s]
        if s.isdigit() and int(s) in numeric:
            return numeric[int(s)]
        return None
    return lookup


# --------------------------------------------------------------- prévia (Qt)
def preview(parent, title, intro, changes, problems, apply_label='Aplicar alterações'):
    """Mostra o que vai mudar. ``changes``/``problems``: dicionários com Linha, Item, Campo, Antes, Depois / Situação.
    Devolve True se o pesquisador confirmar."""
    from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QTabWidget, QDialogButtonBox
    from ui_common import PagedPanel, fit_window
    d = QDialog(parent); d.setWindowTitle(title); fit_window(d, 1100, 700); lay = QVBoxLayout(d)
    win = getattr(parent, 'window', parent)
    win = win() if callable(win) else win  # as telas guardam a janela principal em .window
    n_items = len({c['Item'] for c in changes})
    head = QLabel(f'{intro}<br><b>{len(changes)}</b> alteração(ões) em <b>{n_items}</b> item(ns)'
                  + (f' • <b>{len(problems)}</b> linha(s) não aplicada(s) — confira a aba “Não aplicadas”.' if problems else '.')
                  + '<br>Nada muda até você clicar em “' + apply_label + '”. A importação fica registrada no log.')
    head.setWordWrap(True); head.setObjectName('Guide'); lay.addWidget(head)
    tabs = QTabWidget(); lay.addWidget(tabs, 1)
    tabs.addTab(PagedPanel(win, ['Linha', 'Item', 'Campo', 'Antes', 'Depois'], changes,
                           'importacao_alteracoes', widths={'Item': 260, 'Antes': 260, 'Depois': 260}), f'Alterações ({len(changes)})')
    tabs.addTab(PagedPanel(win, ['Linha', 'Item', 'Situação'], problems,
                           'importacao_nao_aplicadas', widths={'Item': 260, 'Situação': 520}), f'Não aplicadas ({len(problems)})')
    box = QDialogButtonBox(); ok = box.addButton(apply_label, QDialogButtonBox.AcceptRole); box.addButton('Cancelar', QDialogButtonBox.RejectRole)
    ok.setObjectName('Primary'); ok.setEnabled(bool(changes)); box.accepted.connect(d.accept); box.rejected.connect(d.reject); lay.addWidget(box)
    return d.exec() == QDialog.Accepted


def choose_file(parent, title):
    from PySide6.QtWidgets import QFileDialog
    path, _ = QFileDialog.getOpenFileName(parent, title, '', FILE_FILTER)
    return path


def read_or_warn(parent, path, required_any):
    """Lê a planilha; avisa (e devolve None) se faltar a coluna-chave."""
    from PySide6.QtWidgets import QMessageBox
    try:
        cols, rows = read_table(path)
    except Exception as exc:
        QMessageBox.warning(parent, 'Importar planilha', f'Não foi possível ler o arquivo:\n{exc}'); return None
    if not rows:
        QMessageBox.information(parent, 'Importar planilha', 'A planilha está vazia (só cabeçalho ou nenhuma linha).'); return None
    for group in required_any:
        if not find_col(cols, *group):
            QMessageBox.warning(parent, 'Importar planilha', f'A planilha precisa ter a coluna “{group[0]}”.\n\nColunas encontradas: '
                                + ', '.join(cols[:20]) + '\n\nDica: exporte a tabela pelo próprio programa, edite e importe o mesmo arquivo.')
            return None
    return cols, rows
