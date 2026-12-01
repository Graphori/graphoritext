"""Auxiliares de teste: preparar o corpus pela mesma API usada pela interface."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def prepare(project, terms=(), indicate=True, language='pt'):
    """Compostos aplicados; por padrão também idioma informado e indicação de erros
    feita (ordem exigida antes das stopwords e da análise)."""
    from preparation import apply_compounds
    project.ensure_uids()
    res = apply_compounds(project.data['rows'], list(terms))
    rid = project.record_preparation(res['rows'], list(terms), res['method'], res['replacements'], project.row_hashes())
    if language and not project.data.get('language'):
        project.data['language'] = language
    if indicate:
        project.data['normalization']['scan_fp'] = rid
    return rid


def drain(app, window, timeout=60):
    deadline = time.monotonic() + timeout
    while window.jobs and time.monotonic() < deadline:
        app.processEvents(); time.sleep(.003)
    app.processEvents()
    return not window.jobs
