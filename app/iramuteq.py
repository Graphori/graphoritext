"""Compatibilidade com o formato de corpus do IRaMuTeQ: verificação e exportação.

Decisões desta implementação:
* Nomes de variáveis: uma versão anterior gerava nomes com sublinhado (``faixa_etaria``),
  mas o IRaMuTeQ separa variável e modalidade no primeiro sublinhado — o
  cabeçalho ficava ``*faixa_etaria_x`` (variável "faixa"). Aqui o nome da
  variável não contém sublinhado; a modalidade pode conter.
* IDs: adaptação para letras/números minúsculos com tabela de correspondência;
  colisões após a adaptação bloqueiam a exportação (nada é renumerado).
* Linhas de texto iniciadas por **** dividiriam a unidade no IRaMuTeQ e
  bloqueiam a exportação até serem corrigidas.
* Valores ausentes (vazio, sem_info, NA…) não geram modalidade.

Esta compatibilidade refere-se ao formato do arquivo. Não implica
equivalência estatística entre análises do GraphoriText e do IRaMuTeQ.
"""
import re
import unicodedata
from collections import Counter
from pathlib import Path

MISSING = {'', 'nao_informado', 'sem_info', 'n_a', 'na', 'none', 'null', 'ni', 'nan'}


def ascii_key(value):
    t = unicodedata.normalize('NFKD', str(value)).encode('ascii', 'ignore').decode().lower()
    return t


def var_name(name):
    """Nome de variável sem acentos, espaços ou sublinhado."""
    return re.sub(r'[^a-z0-9]+', '', ascii_key(name))


def modality(value):
    return re.sub(r'_+', '_', re.sub(r'[^a-z0-9]+', '_', ascii_key(value))).strip('_')[:80].rstrip('_')


def id_key(value):
    return re.sub(r'[^a-z0-9]+', '', ascii_key(value))


def is_missing(value):
    return modality(value) in MISSING


def header(row, variables):
    parts = ['****', '*id_' + id_key(row.get('ID', ''))]
    for v in variables:
        val = row.get(v, '')
        if not is_missing(val):
            parts.append(f'*{var_name(v)}_{modality(val)}')
    return ' '.join(parts)


def check(rows, columns, variables=None):
    """Verificação do corpus. Retorna lista de dicts Gravidade/Item/ID/Detalhe."""
    variables = [v for v in (variables if variables is not None else columns) if v not in ('ID', 'Texto')]
    issues = []

    def add(level, item, ident, detail):
        issues.append(dict(Gravidade=level, Item=item, ID=ident, Detalhe=detail))
    ids = [str(r.get('ID', '')) for r in rows]
    for i, x in enumerate(ids):
        if not x.strip():
            add('Bloqueia', 'ID vazio', '', f'linha {i+1}')
    for x, n in Counter(ids).items():
        if x.strip() and n > 1:
            add('Bloqueia', 'ID duplicado', x, f'{n} ocorrências')
    adapted = {}
    for x in ids:
        k = id_key(x)
        if x.strip() and not k:
            add('Bloqueia', 'ID sem letras/números', x, 'não pode ser adaptado ao IRaMuTeQ')
        adapted.setdefault(k, []).append(x)
    for k, origs in adapted.items():
        if k and len(set(origs)) > 1:
            add('Bloqueia', 'Colisão de IDs após adaptação', ', '.join(sorted(set(origs))), f'todos viram *id_{k}')
    names = {}
    for v in variables:
        n = var_name(v)
        if not n:
            add('Bloqueia', 'Variável sem nome utilizável', v, 'renomeie a coluna')
        names.setdefault(n, []).append(v)
        if n in ('id',):
            add('Bloqueia', 'Variável reservada', v, '"id" é reservado ao identificador')
    for n, vs in names.items():
        if n and len(vs) > 1:
            add('Bloqueia', 'Colisão de nomes de variáveis', ', '.join(vs), f'todas viram *{n}_')
    for v in variables:
        mods = {}
        for r in rows:
            val = str(r.get(v, ''))
            if not is_missing(val):
                mods.setdefault(modality(val), set()).add(val)
        for m, vals in mods.items():
            if len(vals) > 1:
                add('Aviso', 'Modalidades fundidas', v, f'{sorted(vals)[:4]} → {m}')
        miss = sum(1 for r in rows if is_missing(r.get(v, '')))
        if miss:
            add('Aviso', 'Valores ausentes', v, f'{miss} texto(s) sem modalidade nesta variável (omitida no cabeçalho)')
    for r in rows:
        t = str(r.get('Texto', ''))
        ident = r.get('ID', '')
        if not t.strip():
            add('Bloqueia', 'Texto vazio', ident, '')
        if re.search(r'(?m)^[ \t]*\*{4}', t):
            add('Bloqueia', 'Linha iniciada por ****', ident, 'dividiria o texto no IRaMuTeQ; edite o texto')
        if '�' in t:
            add('Aviso', 'Caractere de substituição (�)', ident, 'possível erro de codificação na extração')
        if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', t):
            add('Aviso', 'Caracteres de controle', ident, 'serão removidos na exportação')
        if '*' in t:
            add('Aviso', 'Asterisco no texto', ident, 'o IRaMuTeQ usa * em marcações; confira')
    return issues


def blocking(issues):
    return [i for i in issues if i['Gravidade'] == 'Bloqueia']


def export(path, rows, columns, variables, encoding='utf-8'):
    """Grava o corpus .txt. Retorna (caminho, tabela_de_correspondência)."""
    issues = check(rows, columns, variables)
    bad = blocking(issues)
    if bad:
        raise ValueError('Exportação bloqueada:\n' + '\n'.join(f"{b['Item']}: {b['ID']} {b['Detalhe']}" for b in bad[:30]))
    blocks = []; mapping = []
    for r in rows:
        text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', ' ', str(r.get('Texto', ''))).strip('\r\n')
        h = header(r, variables)
        blocks.append(h + '\n' + text)
        mapping.append({'ID original': r.get('ID', ''), 'ID IRaMuTeQ': id_key(r.get('ID', '')), 'Cabeçalho': h})
    Path(path).write_text('\n'.join(blocks) + '\n', encoding=encoding)
    return Path(path), mapping
