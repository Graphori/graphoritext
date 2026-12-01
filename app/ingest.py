"""Entrada de material em diferentes estágios: documentos brutos, textos
extraídos, tabelas, corpus IRaMuTeQ e saídas preparadas no NotebookLM.

Decisões desta implementação:
* PDF: o OCR passa a ser decidido por página (uma versão anterior só recorria ao OCR se
  o documento inteiro tivesse menos de 80 caracteres, perdendo páginas
  digitalizadas em PDFs mistos). O método de cada página é registrado.
* IDs: o GraphoriText aceita hífen e sublinhado nos IDs (a origem exigia só letras
  e números); a adaptação para o IRaMuTeQ é feita na exportação, com tabela de
  correspondência e bloqueio de colisões.
* Nada é enviado a serviços externos. OCR é local (RapidOCR, opcional).
* A leitura gera uma *interpretação* para revisão; nada entra no projeto antes
  da confirmação do pesquisador.
"""
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from core import Cancelled, parse_iramuteq, read_text_file, validate_ids, import_corpus

DOC_EXT = {'.pdf', '.docx', '.txt'}
TABLE_EXT = {'.xlsx', '.csv', '.tsv'}
CHART_EXT = {'.svg', '.png', '.jpg', '.jpeg'}


@dataclass
class Interpretation:
    """Resultado da leitura para conferência antes de importar."""
    kind: str
    description: str
    columns: list = field(default_factory=lambda: ['ID', 'Texto'])
    rows: list = field(default_factory=list)
    issues: list = field(default_factory=list)
    failures: list = field(default_factory=list)
    prepared_hint: str = ''


def docx_text(path):
    """Parágrafos e células de tabela de um DOCX, sem executar macros."""
    with zipfile.ZipFile(path) as pkg:
        xml = pkg.read('word/document.xml')
    root = ElementTree.fromstring(xml)
    ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    blocks = []
    for p in root.iter(f'{ns}p'):
        t = ''.join(n.text or '' for n in p.iter(f'{ns}t')).strip()
        if t:
            blocks.append(t)
    return '\n'.join(blocks)


def ocr_available():
    try:
        import rapidocr  # noqa: F401
        import cv2  # noqa: F401
        return True
    except Exception:
        return False


_OCR = None


def _ocr_engine():
    global _OCR
    if _OCR is None:
        from rapidocr import RapidOCR
        _OCR = RapidOCR()
    return _OCR


def ocr_texts(result):
    """Normaliza as diferentes APIs do RapidOCR (lista de textos)."""
    payload = result[0] if isinstance(result, tuple) and result and not hasattr(result, 'txts') else result
    if hasattr(payload, 'txts'):
        return [str(x) for x in (getattr(payload, 'txts', None) or [])]
    out = []
    for item in (payload or []):
        try:
            if len(item) >= 3 and isinstance(item[1], str):
                out.append(item[1])
            elif len(item) >= 2 and isinstance(item[1], (list, tuple)) and item[1]:
                out.append(str(item[1][0]))
        except Exception:
            pass
    return out


def pdf_text(path, ocr='auto', min_chars=25, cancel=None):
    """Extrai texto nativo; páginas com menos de ``min_chars`` caracteres vão
    para OCR local quando disponível. Retorna (texto, método, detalhe)."""
    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
    except Exception as exc:
        raise RuntimeError('Leitura de PDF requer PyMuPDF (pip install pymupdf).') from exc
    pages = []; methods = []
    can_ocr = ocr != 'nunca' and ocr_available()
    with fitz.open(path) as doc:
        for n, page in enumerate(doc, 1):
            if cancel is not None and cancel():
                raise Cancelled('Leitura cancelada.')
            text = page.get_text('text', sort=True).strip()
            if len(text) < min_chars and can_ocr:
                import cv2
                import numpy as np
                pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0), alpha=False)
                arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
                arr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR if pix.n == 4 else cv2.COLOR_RGB2BGR)
                got = ' '.join(ocr_texts(_ocr_engine()(arr))).strip()
                if got:
                    text = got; methods.append(f'p{n}:ocr')
                else:
                    methods.append(f'p{n}:vazia')
            else:
                methods.append(f'p{n}:' + ('nativo' if text else 'vazia'))
            if text:
                pages.append(text)
    kinds = {m.split(':')[1] for m in methods}
    if 'ocr' in kinds:
        method = 'misto_ocr' if 'nativo' in kinds else 'ocr_rapidocr'
    elif 'nativo' in kinds:
        # Páginas sem texto num PDF nativo: em branco (OCR nada encontrou) ou não examinadas sem OCR.
        method = 'texto_nativo' if can_ocr or 'vazia' not in kinds else 'texto_nativo_paginas_sem_texto_revisar'
    else:
        method = 'texto_insuficiente_requer_revisao'
    return '\n\n'.join(pages), method, ','.join(methods)


def id_from_filename(name):
    """ID previsível pelo nome: P001.docx → P001; Registro_002.txt → REGISTRO_002?
    Privilegia código letras+números; senão usa o nome sem extensão."""
    stem = Path(name).stem
    m = re.search(r'(?i)(?:^|[_\- ])([a-z]{1,8}\d{1,8})(?:[_\- ]|$)', stem)
    if m:
        return m.group(1).upper()
    m = re.fullmatch(r'\d+', stem)
    if m:
        return stem
    return re.sub(r'\s+', '_', stem.strip())


def read_document(path, ocr='auto', cancel=None):
    path = Path(path); ext = path.suffix.lower()
    if ext == '.docx':
        return docx_text(path), 'word_docx'
    if ext == '.txt':
        text, enc = read_text_file(path)
        return text, f'txt_{enc}'
    if ext == '.pdf':
        text, method, detail = pdf_text(path, ocr, cancel=cancel)
        return text, f'pdf_{method} [{detail}]'
    raise ValueError(f'Formato não suportado: {path.name}')


def sheet_names(path):
    path = Path(path)
    if path.suffix.lower() != '.xlsx':
        return ['']
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True)
    try:
        return list(wb.sheetnames)
    finally:
        wb.close()


def read_sheet(path, sheet=''):
    path = Path(path)
    if path.suffix.lower() in ('.csv', '.tsv', '.txt'):
        import csv
        from io import StringIO
        text, _ = read_text_file(path)
        first = text.split('\n', 1)[0]
        delim = max(('\t', ';', ','), key=first.count)
        reader = csv.DictReader(StringIO(text), delimiter=delim)
        cols = [c.strip() for c in reader.fieldnames or []]
        return cols, [dict(zip(cols, (v if v is not None else '' for v in r.values()))) for r in reader]
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb[sheet] if sheet else wb.active
        values = list(ws.values)
    finally:
        wb.close()
    if not values:
        return [], []
    cols = [str(v or '').strip() or f'coluna_{i+1}' for i, v in enumerate(values[0])]
    rows = [dict(zip(cols, ('' if v is None else str(v) for v in r))) for r in values[1:] if any(v not in (None, '') for v in r)]
    return cols, rows


def analyze_sheet(path, sheet=''):
    """Sugere coluna textual (maior média de caracteres) e coluna de ID."""
    cols, rows = read_sheet(path, sheet)
    if not rows:
        raise ValueError('A planilha não contém linhas de dados.')
    means = {c: sum(len(str(r.get(c, '')).strip()) for r in rows) / len(rows) for c in cols}
    norm = {re.sub(r'[^a-z0-9]+', '_', c.casefold()).strip('_'): c for c in cols}
    id_col = next((norm[k] for k in ('id', 'id_iramuteq', 'id_documento', 'id_participante', 'participante', 'codigo', 'cod') if k in norm), '')
    text_col = next((c for c in cols if c.casefold() in ('texto', 'text', 'corpus')), None) or max(cols, key=lambda c: means[c])
    return dict(columns=cols, rows=len(rows), means=means, id_column=id_col, text_column=text_col)


def table_to_rows(path, text_column, id_column='', sheet='', one_text=False):
    cols, data = read_sheet(path, sheet)
    if text_column not in cols:
        raise ValueError('Coluna textual não encontrada.')
    if one_text:
        text = '\n'.join(str(r.get(text_column, '')) for r in data)
        return ['ID', 'Texto', 'Arquivo', 'Extração'], [dict(ID=id_from_filename(Path(path).name), Texto=text, Arquivo=Path(path).name,
                                                             Extração=f'planilha_reunida; aba={sheet}; coluna={text_column}')]
    if id_column and id_column not in cols:
        raise ValueError('Coluna de ID não encontrada.')
    others = [c for c in cols if c not in (text_column, id_column)]
    out_cols = ['ID', 'Texto'] + others
    rows = []
    for i, r in enumerate(data, 1):
        row = dict(ID=str(r.get(id_column, '')).strip() if id_column else f'{i:03d}', Texto=str(r.get(text_column, '')))
        for c in others:
            row[c] = str(r.get(c, ''))
        rows.append(row)
    return out_cols, rows


def detect_material(paths):
    """Identifica o tipo provável do material para orientar a escolha."""
    paths = [Path(p) for p in paths]
    exts = {p.suffix.lower() for p in paths}
    if exts <= CHART_EXT:
        return 'resultado', 'Gráfico/resultado externo (SVG ou imagem) — abrir no editor gráfico.'
    if len(paths) == 1 and exts <= {'.txt'}:
        text, _ = read_text_file(paths[0])
        if text.lstrip('﻿ \t\r\n').startswith('****'):
            return 'iramuteq', 'Corpus no formato IRaMuTeQ (cabeçalhos ****).'
        first = text.split('\n', 1)[0]
        if any(h in first.casefold().split(d) for d in ('\t', ';', ',') for h in ('texto', 'text', 'corpus')):
            return 'tabela', 'Tabela em texto delimitado com coluna Texto.'
        return 'documentos', 'Texto simples — um documento.'
    if exts <= TABLE_EXT and len(paths) == 1:
        return 'tabela', 'Tabela (uma linha por texto).'
    if exts <= DOC_EXT | TABLE_EXT:
        return 'documentos', f'{len(paths)} documento(s) — um texto por arquivo, ou arquivo consolidado com cabeçalhos ****.'
    return 'desconhecido', 'Formato não reconhecido.'


def prepared_hint(rows):
    from preparation import existing_compounds
    top, total = existing_compounds(rows, 15)
    if not total:
        return ''
    return (f'{total} ocorrência(s) de formas já unidas por sublinhado foram encontradas '
            f'(ex.: {", ".join(w for w, _ in top[:8])}). Se o corpus já foi preparado, declare essa condição: '
            'os compostos existentes serão preservados e não serão transformados novamente.')


def interpret(paths, mode, options=None, progress=None, cancel=None):
    """Lê o material e devolve uma Interpretação para revisão.

    mode: 'documentos' (um texto por arquivo), 'consolidado' (cabeçalhos **** dentro
    de TXT/DOCX/PDF — inclusive saída do NotebookLM), 'tabela', 'iramuteq'.
    """
    options = options or {}
    paths = [Path(p) for p in paths]
    total = max(1, len(paths))
    if mode in ('tabela', 'iramuteq'):
        p = paths[0]
        if mode == 'iramuteq':
            text, enc = read_text_file(p)
            cols, rows = parse_iramuteq(text.lstrip('﻿'), validate=False)
            desc = f'{len(rows)} textos lidos de {p.name} ({enc}); IDs e variáveis dos cabeçalhos preservados.'
        else:
            if options.get('text_column'):
                cols, rows = table_to_rows(p, options['text_column'], options.get('id_column', ''), options.get('sheet', ''))
            else:
                cols, rows = import_corpus(p, options.get('sheet') or None)
            desc = f'{len(rows)} linhas lidas de {p.name}; uma linha por texto.'
        it = Interpretation(mode, desc, cols, rows)
    else:
        rows = []; failures = []; cols = ['ID', 'Texto', 'Arquivo', 'Extração']
        for i, p in enumerate(paths):
            if cancel is not None and cancel():
                raise Cancelled('Leitura cancelada. Nada foi importado.')
            if progress:
                progress(int(100 * i / total))
            try:
                if p.suffix.lower() in TABLE_EXT:
                    o = options.get('tables', {}).get(str(p)) or {}
                    tc = o.get('text_column') or analyze_sheet(p, o.get('sheet', ''))['text_column']
                    c2, r2 = table_to_rows(p, tc, o.get('id_column', ''), o.get('sheet', ''), one_text=(mode == 'documentos'))
                    for c in c2:
                        if c not in cols:
                            cols.append(c)
                    for r in r2:
                        r.setdefault('Arquivo', p.name); r.setdefault('Extração', 'planilha')
                    rows.extend(r2); continue
                text, method = read_document(p, options.get('ocr', 'auto'), cancel)
                if mode == 'consolidado':
                    c2, r2 = parse_iramuteq(text.lstrip('﻿'), validate=False)
                    for c in c2:
                        if c not in cols:
                            cols.append(c)
                    for k, r in enumerate(r2, 1):
                        r.update(Arquivo=p.name, Extração=f'{method}; unidade={k}')
                    rows.extend(r2)
                else:
                    rows.append(dict(ID=id_from_filename(p.name), Texto=text, Arquivo=p.name, Extração=method))
            except Cancelled:
                raise
            except Exception as exc:
                failures.append(f'{p.name}: {exc}')
        for r in rows:
            for c in cols:
                r.setdefault(c, '')
        it = Interpretation(mode, f'{len(rows)} texto(s) de {len(paths)} arquivo(s); {len(failures)} falha(s).', cols, rows, failures=failures)
    # Pendências explícitas — nunca renumeração silenciosa.
    try:
        validate_ids(it.rows)
    except ValueError as exc:
        it.issues.append(str(exc))
    empty = [r['ID'] for r in it.rows if not str(r.get('Texto', '')).strip()]
    if empty:
        it.issues.append(f'{len(empty)} texto(s) vazio(s): ' + ', '.join(map(str, empty[:15])))
    review = [r['ID'] for r in it.rows if 'revis' in str(r.get('Extração', '')) or 'ocr' in str(r.get('Extração', ''))]
    if review:
        it.issues.append(f'{len(review)} texto(s) extraído(s) por OCR ou com camada textual insuficiente — revise: ' + ', '.join(map(str, review[:15])))
    it.prepared_hint = prepared_hint(it.rows)
    if progress:
        progress(100)
    return it
