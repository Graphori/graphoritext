"""Idioma do corpus e lista de palavras vazias (stopwords).

Ordem metodológica aplicada pelo GraphoriText:
1. idioma informado; 2. termos compostos revisados e aplicados; 3. indicação de
possíveis erros de redação; 4. só então as stopwords são *indicadas* para possível
remoção — e apenas na escolha de palavras de cada análise. Nada é removido do
corpus; o pesquisador marca e desmarca.

A lista padrão é a "stopwords_portugues_ingles_ampliada" fornecida pelo usuário
(português + inglês). O pesquisador pode trocá-la por outra lista (TXT, uma
palavra por linha); a lista usada é copiada no projeto e registrada em cada
análise, para reprodução.

Negações ("não", "nunca", "nem", "not"…) constam da lista, mas, por decisão
metodológica, começam MARCADAS (mantidas) e com aviso: removê-las muda o sentido.
"""
import unicodedata
from pathlib import Path

LANGUAGES = {'pt': 'Português', 'en': 'Inglês', 'pt-en': 'Português e inglês'}
DEFAULT_LIST = 'stopwords_portugues_ingles_ampliada.txt'
NEGATIONS = {'não', 'nao', 'nunca', 'jamais', 'nem', 'nada', 'ninguém', 'ninguem', 'nenhum', 'nenhuma', 'nenhuns', 'nenhumas',
             'tampouco', 'sequer', 'not', 'no', 'never', 'nor', 'none', 'nobody', 'nothing', 'nowhere', 'neither', 'cannot'}


def _norm(word):
    return unicodedata.normalize('NFC', word.strip().lower())


def read_list(path):
    """TXT (uma palavra por linha; # inicia comentário) ou planilha XLSX/CSV (primeira coluna, ou a coluna Palavra)."""
    path = Path(path); words = []
    if path.suffix.lower() in ('.xlsx', '.xlsm', '.csv', '.tsv'):
        import table_import as TI
        cols, rows = TI.read_table(path)
        col = TI.find_col(cols, 'Palavra', 'Stopword', 'Palavra vazia', 'Termo', 'Forma') or (cols[0] if cols else None)
        lines = [r.get(col, '') for r in rows] if col else []
        if col and col == (cols[0] if cols else None) and not TI.find_col(cols, 'Palavra', 'Stopword', 'Palavra vazia', 'Termo', 'Forma'):
            lines = [col] + lines  # sem cabeçalho reconhecível: a primeira linha também é palavra
    else:
        lines = path.read_text(encoding='utf-8-sig').splitlines()
    for line in lines:
        w = _norm(str(line).split('#', 1)[0])
        if w and w not in words:
            words.append(w)
    return words


def default_list():
    path = Path(__file__).resolve().parent / 'assets' / DEFAULT_LIST
    return dict(source=DEFAULT_LIST, words=read_list(path))


def stopword_set(project):
    """Lista do projeto (copiada nele); se ainda não houver, a padrão."""
    sw = project.data.get('stopwords') or default_list()
    return set(sw['words'])


def ensure_list(project):
    if not project.data.get('stopwords'):
        project.data['stopwords'] = default_list()
    return project.data['stopwords']


def is_negation(word):
    return word in NEGATIONS


def language_label(code):
    return LANGUAGES.get(code or '', 'não informado')
