"""GraphoriText: dados, revisões e persistência, sem dependência da interface.

Esquema 2 (versão 0.5.0)
------------------------
* ``rows`` é a base de trabalho editável. Cada linha tem um identificador
  interno estável (``__uid__``), distinto do ID textual do pesquisador e do
  número da linha na tela. Ele nunca é exportado nem exibido como variável.
* ``revisions`` guarda versões imutáveis do corpus (origem importada,
  preparação de compostos, normalização, entradas de análises). Revisões são
  compartilhadas: várias análises sobre o mesmo corpus apontam para a mesma
  revisão, em vez de cada uma guardar uma cópia.
* No disco, textos idênticos são gravados uma única vez (``blobs`` por SHA-1).
* As etapas registram a impressão digital do texto de entrada; alterar somente
  variáveis ou IDs não invalida a preparação, alterar texto invalida apenas as
  etapas que dependem dele (e os resultados históricos são preservados).
"""
import copy
import csv
csv.field_size_limit(2**31-1)
import hashlib
import json
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

VERSION = '0.9.12'
APP_NAME = 'GraphoriText'
PROJECT_EXT = '.graphoritext'
LEGACY = 'CORPLEXA'  # nome interno das versões até 0.9.0: só para abrir projetos e preferências gravados por elas
SCHEMA = 2
UID = '__uid__'
BLOB = '__texto_blob__'
XLSX_CELL_LIMIT = 32767
NOTICE = ('A edição manual pode alterar a representação visual dos resultados. '
          'Distorções provenientes dessa edição são de responsabilidade do usuário, '
          'e não do software. Os dados analíticos e o gráfico original serão preservados. '
          'Deseja habilitar a edição?')


class Cancelled(Exception):
    """Cancelamento cooperativo solicitado pelo usuário."""


def now():
    """Horário UTC ISO-8601 (armazenamento). A interface mostra o horário local."""
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def local_time(iso):
    try:
        return datetime.fromisoformat(iso).astimezone().strftime('%d/%m/%Y %H:%M:%S')
    except Exception:
        return str(iso or '')


_WORD_RE = r"[^\W\d_]+(?:[_’-][^\W\d_]+)*"
_NUMBER_RE = r"\d+(?:[.,]\d+)*"


class _Tokenizer:
    """Divide o texto em palavras. Por padrão, números ficam de fora; com a opção do projeto
    "Considerar números como palavras" (Corpus), números como 22, 2020 ou 3,5 também viram formas."""

    def __init__(self):
        self.set_numbers(False)

    def set_numbers(self, on):
        self.numbers = bool(on)
        self._re = re.compile(f'{_WORD_RE}|{_NUMBER_RE}' if self.numbers else _WORD_RE, re.UNICODE)

    @property
    def pattern(self):
        return self._re.pattern

    def findall(self, text):
        return self._re.findall(text)

    def finditer(self, text):
        return self._re.finditer(text)


TOKEN_RE = _Tokenizer()


def tokens(text):
    return TOKEN_RE.findall(unicodedata.normalize('NFC', text).lower())


def text_hash(text):
    return hashlib.sha1(str(text).encode('utf-8', 'surrogatepass')).hexdigest()


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    import os, uuid
    tmp = path.with_name(f'{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp')  # único: duas janelas não colidem
    try:
        with tmp.open('w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def lexical_summary(rows, progress=None):
    count = Counter(); documents = Counter(); empty = 0
    total = max(1, len(rows))
    for i, row in enumerate(rows):
        text = str(row.get('Texto', ''))
        if not text.strip():
            empty += 1
        local = Counter(m.group(0) for m in TOKEN_RE.finditer(unicodedata.normalize('NFC', text).lower()))
        count.update(local); documents.update(local.keys())
        if progress:
            progress(int(100 * (i + 1) / total))
    return dict(entries=[dict(Palavra=w, Frequência=n, Textos=documents[w]) for w, n in sorted(count.items(), key=lambda x: (-x[1], x[0]))],
                occurrences=sum(count.values()), hapax=sum(n == 1 for n in count.values()), empty=empty)


def public_row(row, columns):
    return {c: row.get(c, '') for c in columns}


class Project:
    """Projeto GraphoriText. ``data`` é serializável; caches ficam fora dele."""

    def __init__(self):
        self.data = self.blank()
        self._hash_cache = {}
        self._lexical = None; self._lexical_key = None
        self._effective = None; self._effective_key = None
        self.text_version = 0; self.meta_version = 0

    @staticmethod
    def blank():
        return dict(format='GRAPHORITEXT', schema=SCHEMA, version=VERSION, created=now(),
                    columns=['ID', 'Texto'], rows=[], next_uid=1, language='', stopwords=None,
                    source=None, revisions={}, material=dict(kind='', intent='', declared_prepared=False, notes=''),
                    compounds=dict(scan=None, candidates=[], review={}),
                    preparation=None,
                    normalization=dict(params=None, suggestions=[], scan_fp=None, applied=None),
                    analyses=[], analysis_configs={}, charts=[], logs=[], decisions=[], selected={}, migrations=[])

    # ------------------------------------------------------------------ util
    def log(self, action, detail=''):
        self.data['logs'].append(dict(Data=now(), Ação=action, Detalhes=detail))

    def decide(self, decision, justification, origin='Pesquisador'):
        """Decisões metodológicas. ``origin`` distingue registro automático
        de justificativa escrita pelo pesquisador."""
        self.data['decisions'].append(dict(Data=now(), Decisão=decision, Justificativa=justification, Origem=origin))

    def touch(self, text=True):
        """Informa mudança. ``text=False`` para mudanças só de IDs/variáveis."""
        self.meta_version += 1
        if text:
            self.text_version += 1
        self._effective = None

    def invalidate_corpus(self):  # compatibilidade 0.4
        self.touch(True)

    def hash_of(self, s):
        hit = self._hash_cache.get(id(s))
        if hit is not None and hit[0] is s:
            return hit[1]
        h = text_hash(s)
        self._hash_cache[id(s)] = (s, h)
        return h

    def ensure_uids(self, rows=None):
        rows = self.data['rows'] if rows is None else rows
        for r in rows:
            if not r.get(UID):
                r[UID] = f"u{self.data['next_uid']:07d}"
                self.data['next_uid'] += 1
        return rows

    def text_fingerprint(self, rows=None):
        rows = self.data['rows'] if rows is None else rows
        h = hashlib.sha1()
        for r in rows:
            h.update(str(r.get(UID, '')).encode()); h.update(b'\0')
            h.update(self.hash_of(str(r.get('Texto', ''))).encode()); h.update(b'\1')
        return h.hexdigest()

    def row_hashes(self, rows=None):
        rows = self.data['rows'] if rows is None else rows
        return {r[UID]: self.hash_of(str(r.get('Texto', ''))) for r in rows}

    # ------------------------------------------------------------- revisões
    def add_revision(self, kind, label, rows, columns=None, parent=None, meta=None, reuse=True):
        """Registra uma revisão imutável. Reutiliza revisão idêntica existente."""
        columns = list(columns or self.data['columns'])
        frozen = [dict(r) for r in rows]
        fp_h = hashlib.sha1()
        fp_h.update(json.dumps(columns, ensure_ascii=False).encode())
        for r in frozen:
            fp_h.update(json.dumps({k: (self.hash_of(v) if k == 'Texto' else v) for k, v in sorted(r.items()) if k in columns or k == UID}, ensure_ascii=False).encode())
        fp = fp_h.hexdigest()
        if reuse:
            for rid, rev in self.data['revisions'].items():
                if rev.get('fingerprint') == fp and rev.get('kind') == kind:
                    return rid
        rid = f"r{len(self.data['revisions'])+1:04d}-{fp[:8]}"
        self.data['revisions'][rid] = dict(id=rid, kind=kind, label=label, created=now(), parent=parent,
                                           columns=columns, rows=frozen, fingerprint=fp, meta=meta or {})
        return rid

    def revision(self, rid):
        return self.data['revisions'].get(rid)

    def revision_rows(self, rid):
        rev = self.revision(rid)
        return rev['rows'] if rev else []

    def set_source(self, file_label):
        self.ensure_uids()
        rid = self.add_revision('origem', f'Origem importada: {file_label}', self.data['rows'])
        self.data['source'] = dict(revision=rid, file=file_label, imported=now(), fingerprint=self.revision(rid)['fingerprint'])
        return rid

    def record_preparation(self, prepared_rows, terms, method, replacements, row_hashes, declared=False, label=None):
        """Registra a preparação de compostos como revisão imutável."""
        rid = self.add_revision('preparação', label or f'Compostos aplicados ({len(terms)} termos)', prepared_rows,
                                parent=(self.data.get('source') or {}).get('revision'))
        self.data['preparation'] = dict(revision=rid, terms=list(terms), created=now(), method=method,
                                        replacements=replacements, row_hashes=row_hashes, declared=declared)
        self.touch(True)
        return rid

    def record_normalization(self, rows, rules, method):
        prep_rid = self.data['preparation']['revision']
        rid = self.add_revision('normalização', f'Normalização ({len(rules)} regras)', rows, parent=prep_rid)
        self.data['normalization']['applied'] = dict(revision=rid, rules=rules, created=now(), input_revision=prep_rid, method=method)
        self.touch(True)
        return rid

    # ----------------------------------------------------- estado das etapas
    def preparation_state(self):
        """Retorna (estado, detalhe). estados: pendente, válida, desatualizada."""
        prep = self.data.get('preparation')
        if not prep:
            return 'pendente', 'Revisão de compostos ainda não confirmada.'
        current = self.row_hashes()
        saved = prep.get('row_hashes', {})
        changed = [u for u, h in current.items() if u in saved and saved[u] != h]
        added = [u for u in current if u not in saved]
        removed = [u for u in saved if u not in current]
        if not (changed or added or removed):
            return 'válida', f"{len(prep.get('terms', []))} composto(s) aplicados; revisão {prep['revision']}."
        return 'desatualizada', (f'{len(changed)} texto(s) alterado(s), {len(added)} adicionado(s), {len(removed)} removido(s) '
                                 'desde a preparação. Reaplique os compostos confirmados.')

    def normalization_state(self):
        norm = self.data['normalization'].get('applied')
        prep = self.data.get('preparation')
        if not norm:
            return 'não aplicada', 'Nenhuma regra de normalização aplicada (etapa opcional).'
        if not prep or norm.get('input_revision') != prep.get('revision'):
            return 'desatualizada', 'A preparação de compostos mudou depois da normalização. Reaplique as regras.'
        return 'válida', f"{len(norm.get('rules', []))} regra(s) aplicadas; revisão {norm['revision']}."

    def base_ready(self):
        """Compostos aplicados e válidos (e normalização, se houver, em dia): define
        qual texto as contagens usam."""
        st, _ = self.preparation_state()
        if st != 'válida':
            return False
        nst, _ = self.normalization_state()
        return nst in ('válida', 'não aplicada')

    def errors_indicated(self):
        """A indicação de possíveis erros de redação foi feita sobre a preparação atual."""
        prep = self.data.get('preparation') or {}
        return bool(prep) and self.data['normalization'].get('scan_fp') == prep.get('revision')

    def analysis_blockers(self):
        """O que falta, na ordem do fluxo, antes de qualquer análise (e da indicação de stopwords)."""
        out = []
        if not self.data.get('language'):
            out.append('Informe o idioma do corpus.')
        st, det = self.preparation_state()
        if st != 'válida':
            out.append('Revise e aplique os termos compostos. ' + det)
        elif not self.errors_indicated():
            out.append('Faça a indicação de possíveis erros de redação (etapa "Erros e variantes").')
        if self.normalization_state()[0] == 'desatualizada':
            out.append('Reaplique as correções de erros e variantes.')
        return out

    def ready_for_analysis(self):
        return self.base_ready() and not self.analysis_blockers()

    def active_base(self):
        """Descrição curta da base usada pelas análises."""
        if not self.base_ready():
            if self.preparation_state()[0] == 'desatualizada':
                return 'Corpus atual (os compostos precisam ser reaplicados)'
            return 'Corpus importado (compostos ainda não revisados)'
        if self.normalization_state()[0] == 'válida':
            return 'Corpus preparado e normalizado'
        return 'Corpus preparado (compostos unidos)'

    # ------------------------------------------------------ corpus efetivo
    def effective_rows(self):
        """Linhas usadas por contagens e análises: texto preparado/normalizado
        quando válido, variáveis e IDs sempre da base de trabalho atual."""
        key = (self.meta_version, self.text_version, id(self.data['rows']),
               (self.data.get('preparation') or {}).get('revision'),
               (self.data['normalization'].get('applied') or {}).get('revision'))
        if self._effective is not None and self._effective_key == key:
            return self._effective
        rows = self.data['rows']
        texts = None
        if self.base_ready():
            rid = self.data['preparation']['revision']
            if self.normalization_state()[0] == 'válida':
                rid = self.data['normalization']['applied']['revision']
            texts = {r.get(UID): r.get('Texto', '') for r in self.revision_rows(rid)}
        if texts is None:
            eff = rows
        else:
            eff = [dict(r, Texto=texts.get(r.get(UID), r.get('Texto', ''))) for r in rows]
        self._effective = eff; self._effective_key = key
        return eff

    def _lex_key(self):
        return (self.text_version, id(self.data['rows']), (self.data.get('preparation') or {}).get('revision'),
                (self.data['normalization'].get('applied') or {}).get('revision'), self.base_ready(), bool(self.data.get('numbers')))

    def set_numbers(self, on):
        """Liga/desliga "Considerar números como palavras". Muda o vocabulário e as próximas análises;
        resultados já calculados ficam como estavam (cada análise registra a opção usada)."""
        self.data['numbers'] = bool(on); TOKEN_RE.set_numbers(on); self._lexical = None
        self.log('Considerar números como palavras', 'ligado' if on else 'desligado')

    def has_lexical(self):
        return self._lexical is not None and self._lexical_key == self._lex_key()

    def set_lexical(self, summary, key=None):
        if key is None or key == self._lex_key():
            self._lexical = summary; self._lexical_key = self._lex_key()

    def lexical_key(self):
        return self._lex_key()

    def summary(self):
        if not self.has_lexical():
            self.set_lexical(lexical_summary(self.effective_rows()))
        return self._lexical

    def vocabulary(self):
        from preparation import term_category
        # A situação da preparação é informada uma vez (faixa da tela e aba Leia-me da
        # exportação), não repetida em cada linha: a coluna diz o tipo da palavra.
        return [dict(r, Categoria=term_category(r['Palavra'])) for r in self.summary()['entries']]

    def variables(self):
        return [c for c in self.data['columns'] if c not in ('ID', 'Texto')]

    def stats(self):
        summary = self.summary()
        return [dict(Indicador=k, Valor=n) for k, n in [
            ('Textos', len(self.data['rows'])), ('Textos vazios', summary['empty']),
            ('Ocorrências', summary['occurrences']), ('Formas distintas', len(summary['entries'])),
            ('Hápax', summary['hapax']), ('Variáveis', len(self.variables())),
            ('Base das contagens', self.active_base())]]

    def pending_items(self):
        """Pendências ainda abertas (as que o pesquisador marcou como resolvidas não entram na contagem)."""
        done = self.data.get('pending_resolved') or {}
        return [p for p in self.pending_all() if p not in done]

    def set_pending_resolved(self, item, resolved):
        """Marca/desmarca uma pendência como resolvida. Vale para aquele texto exato: se a situação mudar
        (outro número, outra etapa), a pendência volta a aparecer. Não libera etapas obrigatórias."""
        done = self.data.setdefault('pending_resolved', {})
        if resolved:
            done[item] = now()
        else:
            done.pop(item, None)
        self.log('Pendência marcada como resolvida' if resolved else 'Pendência reaberta', item)

    def pending_all(self):
        """Itens que precisam de revisão, mostrados no painel de estado."""
        out = []
        if not self.data['rows']:
            return ['Importe ou abra um corpus.']
        st, det = self.preparation_state()
        if st != 'válida':
            out.append('Compostos: ' + det)
        nst, ndet = self.normalization_state()
        if nst == 'desatualizada':
            out.append('Normalização: ' + ndet)
        pend = sum(1 for s in self.data['normalization']['suggestions'] if s.get('Decisão') == 'Pendente')
        if pend:
            out.append(f'Normalização: {pend} sugestão(ões) pendente(s) (opcional).')
        if not self.data.get('language'):
            out.insert(0, 'Idioma do corpus não informado (necessário antes das análises).')
        if self.base_ready() and not self.errors_indicated():
            out.append('Erros de redação: indicação ainda não feita (necessária antes das stopwords e da análise).')
        cur = self.current_analysis_fingerprint() if self.base_ready() else None
        old = [a for a in self.data['analyses'] if cur and a.get('text_fingerprint') and a.get('text_fingerprint') != cur]
        if old:
            out.append(f'Análises: {len(old)} resultado(s) calculado(s) sobre revisão anterior (preservados; recalcule se necessário).')
        return out

    def current_analysis_fingerprint(self):
        return self.text_fingerprint(self.effective_rows())

    # --------------------------------------------------------------- relatório
    def report(self):
        st, det = self.preparation_state(); nst, ndet = self.normalization_state()
        prep = self.data.get('preparation') or {}
        norm = self.data['normalization'].get('applied') or {}
        src = self.data.get('source') or {}
        lines = ['GraphoriText — RELATÓRIO PADRÃO DO CORPUS', f'Versão do programa: {VERSION} • esquema {SCHEMA}',
                 f'Gerado em (UTC): {now()}', '']
        lines += ['== Base de dados', f"Origem: {src.get('file', 'não registrada')}",
                  f"Revisão de origem: {src.get('revision', '—')} • impressão digital {src.get('fingerprint', '—')}",
                  f'Base ativa das contagens: {self.active_base()}', f'Preparação de compostos: {st} — {det}',
                  f'Normalização: {nst} — {ndet}', '']
        lines += ['== Contagens'] + [f"{r['Indicador']}: {r['Valor']}" for r in self.stats()] + ['']
        lines += ['== Regras de contagem',
                  'Formas em minúsculas, Unicode NFC; sequências de letras, admitindo _ ’ e hífen internos;',
                  'números e sinais isolados excluídos; sem lematização; compostos confirmados contam como uma forma.', '']
        terms = prep.get('terms', [])
        lines += ['== Compostos confirmados e aplicados', f"Método: {prep.get('method', '—')}", f'Total: {len(terms)}']
        lines += [f'  {t}' for t in terms] + ['']
        rules = norm.get('rules', [])
        lines += ['== Regras de normalização aplicadas', f'Total: {len(rules)}']
        lines += [f"  {r['Forma']} → {r['Destino']} ({r.get('Categoria', '')})" for r in rules] + ['']
        lines += ['== Análises registradas']
        for a in self.data['analyses']:
            lines.append(f"  {a.get('id')} • {a.get('method')} • revisão {a.get('revision', '—')}")
            if a.get('method_key') == 'chd':
                st = a['result']['stats']
                lines.append(f"     {len(a['result']['classes'])} classes; {st['classificados']} de {st['segmentos_ativos']} segmentos classificados "
                             f"({st['percentual_classificado']}%); classes: " + '; '.join(f"{c['Classe']}: {c['Percentual']}%" for c in a['result']['classes']))
        lines += ['', '== Decisões metodológicas (origem indicada)']
        for d in self.data['decisions']:
            lines.append(f"  [{d.get('Origem', 'Pesquisador')}] {d.get('Data')} — {d.get('Decisão')}: {d.get('Justificativa')}")
        lines += ['', '== Limites', 'Similitude, CHD (método de Reinert), especificidades e AFC são implementações próprias do',
                  'GraphoriText, documentadas no manual e inspiradas nas descrições do IRaMuTeQ; não há equivalência',
                  'numérica declarada com o IRaMuTeQ.', '',
                  '== Guia para complementação pelo pesquisador (preencha; o programa não infere motivações)',
                  'Quais critérios orientaram as correções ortográficas e a normalização?', 'Resposta do pesquisador: ____________________',
                  'Como regionalismos, siglas e termos técnicos foram tratados?', 'Resposta do pesquisador: ____________________',
                  'Qual referencial sustentou a definição dos termos compostos?', 'Resposta do pesquisador: ____________________',
                  'Quais efeitos das transformações sobre a interpretação do corpus foram considerados?', 'Resposta do pesquisador: ____________________']
        return '\n'.join(lines) + '\n'

    # ------------------------------------------------------------ persistência
    def to_disk(self):
        """Estrutura serializável com textos deduplicados. Não copia strings;
        pode ser chamada na thread da interface e serializada em segundo plano."""
        blobs = {}

        def pack(rows):
            out = []
            for r in rows:
                d = {k: v for k, v in r.items() if k != 'Texto'}
                t = r.get('Texto', '')
                if isinstance(t, str) and len(t) >= 64:
                    h = self.hash_of(t); blobs[h] = t; d[BLOB] = h
                else:
                    d['Texto'] = t
                out.append(d)
            return out

        data = {k: v for k, v in self.data.items() if k not in ('rows', 'revisions')}
        data = copy.deepcopy(data)
        data['rows'] = pack(self.data['rows'])
        data['revisions'] = {rid: dict({k: v for k, v in rev.items() if k != 'rows'}, rows=pack(rev['rows']))
                             for rid, rev in self.data['revisions'].items()}
        data['blobs'] = blobs
        data['version'] = VERSION
        # Poda o cache de hashes para os textos ainda referenciados.
        alive = {id(t) for t in blobs.values()}
        self._hash_cache = {k: v for k, v in self._hash_cache.items() if k in alive}
        return data

    def save(self, path):
        atomic_json(path, self.to_disk())

    @classmethod
    def load(cls, path):
        p = cls()
        raw = json.loads(Path(path).read_text(encoding='utf-8'))
        if raw.get('format') not in ('GRAPHORITEXT', LEGACY) or raw.get('schema') not in (1, 2):
            raise ValueError('Formato ou versão de projeto não suportado.')
        if not isinstance(raw.get('rows'), list) or 'Texto' not in raw.get('columns', []):
            raise ValueError('Projeto sem estrutura válida de corpus.')
        if raw['schema'] == 1:
            p.data = migrate_schema1(raw, p)
        else:
            blobs = raw.pop('blobs', {}) or {}

            def unpack(rows):
                out = []
                for r in rows:
                    r = dict(r)
                    if BLOB in r:
                        h = r.pop(BLOB)
                        if h not in blobs:
                            raise ValueError('Projeto corrompido: texto ausente no arquivo.')
                        r['Texto'] = blobs[h]
                    out.append(r)
                return out
            data = cls.blank(); data.update(raw)
            data['rows'] = unpack(raw['rows'])
            data['revisions'] = {rid: dict(rev, rows=unpack(rev.get('rows', []))) for rid, rev in raw.get('revisions', {}).items()}
            p.data = data
        p.data['version'] = VERSION
        p.ensure_uids()
        p.touch(True)
        return p

    # ---------------------------------------------------------- compat 0.4
    def reset_preparation(self):
        """Compatibilidade: na 0.5 a preparação não é apagada; ela fica marcada
        como desatualizada e pode ser reaplicada."""
        self.touch(True)


def migrate_schema1(raw, project):
    """Migração explícita 0.1–0.4 (esquema 1) → esquema 2."""
    data = Project.blank()
    for k in ('columns', 'rows', 'logs', 'decisions', 'charts', 'selected', 'created'):
        if k in raw:
            data[k] = raw[k]
    project.data = data
    project.ensure_uids()
    rows = data['rows']
    data['source'] = dict(revision=project.add_revision('origem', 'Base migrada do esquema 1', rows), file='projeto 0.x',
                          imported=now(), fingerprint='')
    data['source']['fingerprint'] = project.revision(data['source']['revision'])['fingerprint']
    comp = raw.get('compounds') or []
    data['compounds']['review'] = {r['Termo']: dict(Decisão='Confirmado' if r.get('Confirmado') else 'Pendente', Origem=r.get('Origem', ''))
                                   for r in comp if r.get('Termo')}
    data['compounds']['candidates'] = [[r['Termo'], r.get('Ocorrências') or 0, r.get('Textos') or 0, None, None]
                                       for r in comp if r.get('Origem') != 'Definido pelo pesquisador']
    if raw.get('compound_scan'):
        data['compounds']['scan'] = dict(raw['compound_scan'])
    prepared = raw.get('prepared')
    if prepared and len(prepared.get('rows', [])) == len(rows):
        prep_rows = [dict(pr, **{UID: r[UID]}) for pr, r in zip(prepared['rows'], rows)]
        rid = project.add_revision('preparação', 'Preparação migrada do esquema 1', prep_rows)
        data['preparation'] = dict(revision=rid, terms=prepared.get('terms', []), created=prepared.get('created', ''),
                                   method=prepared.get('method', ''), replacements=prepared.get('replacements', []),
                                   row_hashes=project.row_hashes(rows))
    for a in raw.get('analyses', []):
        snap = a.pop('corpus_snapshot', None)
        if snap is not None:
            a['revision'] = project.add_revision('entrada de análise', 'Entrada migrada do esquema 1', snap,
                                                 columns=list(snap[0].keys()) if snap else data['columns'])
        data['analyses'].append(a)
    data['migrations'].append(dict(Data=now(), De='esquema 1', Para='esquema 2',
                                   Detalhes='IDs internos criados; cópias de corpus das análises convertidas em revisões compartilhadas.'))
    data['logs'].append(dict(Data=now(), Ação='Migrar projeto', Detalhes='Esquema 1 → 2; dados e resultados preservados.'))
    return data


# ---------------------------------------------------------------- tabelas
def read_text_file(path):
    """Lê TXT/CSV detectando BOM UTF-16, UTF-8 e, por fim, Windows-1252."""
    raw = Path(path).read_bytes()
    if raw.startswith((b'\xff\xfe', b'\xfe\xff')):
        text, enc = raw.decode('utf-16'), 'utf-16'
    else:
        try:
            text, enc = raw.decode('utf-8-sig'), 'utf-8'
        except UnicodeDecodeError:
            text, enc = raw.decode('cp1252'), 'cp1252'
    # Quebras de linha universais, como na leitura de texto da versão 0.4.
    return text.replace('\r\n', '\n').replace('\r', '\n'), enc


_CONTROL_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')


def export_table(path, columns, rows, xlsx_policy='bloquear', progress=None, cancel=None, about=None):
    """``about``: pares (item, explicação) gravados na aba "Leia-me" do XLSX,
    para que o arquivo explique o que é, de qual base veio e o que significa
    cada coluna."""
    return _export_table(path, columns, rows, xlsx_policy, progress, cancel, about)


def _export_table(path, columns, rows, xlsx_policy='bloquear', progress=None, cancel=None, about=None):
    """Exporta tabela integral. TXT é TSV com aspas; CSV usa ';' e UTF-8 BOM.

    XLSX: o limite de 32.767 caracteres por célula nunca é contornado em
    silêncio. ``xlsx_policy='bloquear'`` (padrão) recusa a exportação;
    ``'dividir'`` — escolha explícita — distribui o excesso em colunas de
    continuação "<coluna> (parte N)" e escapa controles como \\uXXXX,
    registrando isso numa aba "Leia-me".

    A gravação vai para um arquivo temporário e só substitui o destino no
    fim: cancelamento ou erro nunca deixam um arquivo pela metade.
    O XLSX é gravado em fluxo (modo write-only do openpyxl); a versão 0.5.0
    inicial consultava ``max_row`` a cada linha, custo quadrático (409 s para
    61.887 linhas de vocabulário; agora ~1 s).
    """
    path = Path(path)
    suffix = path.suffix.lower()
    rows = rows if isinstance(rows, list) else list(rows)
    total = max(1, len(rows))
    step = max(1, total // 100)

    def tick(i, base=0, span=100):
        if i % step == 0:
            if cancel is not None and cancel():
                raise Cancelled('Exportação cancelada. Nenhum arquivo foi gravado.')
            if progress:
                progress(base + int(span * i / total))
    tmp = path.with_name(path.name + '.parcial')
    try:
        if suffix == '.xlsx':
            from openpyxl import Workbook
            from openpyxl.cell import WriteOnlyCell
            from openpyxl.styles import Font, PatternFill
            from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
            from openpyxl.utils import get_column_letter
            parts = {}
            # 1) Verificação completa antes de gravar qualquer coisa.
            for i, row in enumerate(rows):
                tick(i, 0, 20)
                for c in columns:
                    v = row.get(c, '')
                    if not isinstance(v, str):
                        continue
                    if xlsx_policy == 'dividir':
                        n = len(_CONTROL_RE.sub(lambda m: '\\u%04x' % ord(m.group()), v)) if _CONTROL_RE.search(v) else len(v)
                        if n > XLSX_CELL_LIMIT:
                            parts[c] = max(parts.get(c, 1), -(-n // XLSX_CELL_LIMIT))
                    elif len(v) > XLSX_CELL_LIMIT or ILLEGAL_CHARACTERS_RE.search(v):
                        raise ValueError('Há texto incompatível com XLSX (mais de 32.767 caracteres por célula ou caracteres de controle). '
                                         'Use CSV/TXT para preservar o conteúdo integral ou escolha explicitamente a divisão em colunas de continuação.')
            out_columns = []
            for c in columns:
                out_columns.append(c)
                out_columns += [f'{c} (parte {i})' for i in range(2, parts.get(c, 1) + 1)]
            # 2) Gravação em fluxo.
            wb = Workbook(write_only=True); ws = wb.create_sheet('Tabela')
            for idx in range(1, len(out_columns) + 1):
                ws.column_dimensions[get_column_letter(idx)].width = 35
            ws.freeze_panes = 'A2'
            ws.auto_filter.ref = f'A1:{get_column_letter(len(out_columns))}{len(rows) + 1}'
            head_font = Font(bold=True, color='FFFFFF'); head_fill = PatternFill('solid', fgColor='184D65')
            header = []
            for name in out_columns:
                cell = WriteOnlyCell(ws, value=name); cell.font = head_font; cell.fill = head_fill; header.append(cell)
            ws.append(header)

            def literal(v):
                if isinstance(v, str) and v.startswith('='):
                    cell = WriteOnlyCell(ws, value=v); cell.data_type = 's'  # "=" permanece texto literal
                    return cell
                return v
            for i, row in enumerate(rows):
                tick(i, 20, 75)
                vals = []
                for c in columns:
                    v = row.get(c, '')
                    if c in parts and isinstance(v, str):
                        v = _CONTROL_RE.sub(lambda m: '\\u%04x' % ord(m.group()), v)
                        chunks = [v[k:k + XLSX_CELL_LIMIT] for k in range(0, len(v), XLSX_CELL_LIMIT)] or ['']
                        vals += [literal(x) for x in chunks + [''] * (parts[c] - len(chunks))]
                    else:
                        if isinstance(v, str) and xlsx_policy == 'dividir' and _CONTROL_RE.search(v):
                            v = _CONTROL_RE.sub(lambda m: '\\u%04x' % ord(m.group()), v)
                        vals.append(literal(v))
                ws.append(vals)
            if parts or about:
                info = wb.create_sheet('Leia-me')
                info.column_dimensions['A'].width = 30; info.column_dimensions['B'].width = 110
                for item, text in (about or []):
                    cell = WriteOnlyCell(info, value=item); cell.font = Font(bold=True)
                    info.append([cell, text])
                if parts:
                    info.append([])
                    info.append(['Células longas', 'Exportação com divisão explícita de células longas (escolha do usuário).'])
                    for c, n in parts.items():
                        info.append([c, f'Texto dividido em {n} colunas consecutivas de até 32.767 caracteres; concatene-as na ordem para recompor o original.'])
                    info.append(['Controles', 'Caracteres de controle incompatíveis com XLSX foram escritos como \\uXXXX.'])
            if progress:
                progress(96)
            wb.save(tmp)
        else:
            with tmp.open('w', encoding='utf-8-sig' if suffix == '.csv' else 'utf-8', newline='') as f:
                writer = csv.writer(f, delimiter=';' if suffix == '.csv' else '\t')
                writer.writerow(columns)
                for i, r in enumerate(rows):
                    tick(i)
                    writer.writerow([r.get(c, '') for c in columns])
        tmp.replace(path)
        if progress:
            progress(100)
    finally:
        if tmp.exists():
            tmp.unlink()


def parse_iramuteq(text, validate=True):
    """Separa um corpus IRaMuTeQ em linhas ID/Texto/variáveis sem renumerar IDs."""
    headers = list(re.finditer(r'(?m)^[ \t]*\*{4}([^\r\n]*)(?:\r?\n|$)', text))
    if not headers:
        raise ValueError('Nenhum cabeçalho **** encontrado.')
    if text[:headers[0].start()].strip():
        raise ValueError('Há texto antes do primeiro cabeçalho ****. Identifique essa unidade ou retire o conteúdo externo ao corpus.')
    columns = ['ID', 'Texto']; rows = []
    for i, match in enumerate(headers):
        header = match.group(1)
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        row = {'Texto': text[match.end():end]}
        for token in header.split():
            if not token.startswith('*'):
                raise ValueError(f'Cabeçalho {i+1}: marcador sem asterisco {token!r}.')
            key, sep, value = token[1:].partition('_')
            if not sep or not key or not value:
                raise ValueError(f'Cabeçalho {i+1}: marcador inválido {token!r}.')
            key = 'ID' if key.casefold() == 'id' else key
            if key in row:
                raise ValueError(f'Cabeçalho {i+1}: variável repetida {key}.')
            row[key] = value
            if key not in columns:
                columns.append(key)
        rows.append(row)
    explicit = [r.get('ID') for r in rows]
    if any(v is not None for v in explicit) and any(v is None for v in explicit):
        raise ValueError('Alguns cabeçalhos têm ID e outros não. Complete os IDs para evitar renumeração.')
    if not any(v is not None for v in explicit):
        for i, r in enumerate(rows):
            r['ID'] = str(i + 1).zfill(3)
    for r in rows:
        for c in columns:
            r.setdefault(c, '')
    if validate:
        validate_ids(rows)
    return columns, rows


def import_corpus(path, sheet=None):
    path = Path(path)
    if path.suffix.lower() == '.xlsx':
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            ws = wb[sheet] if sheet else wb.active
            values = list(ws.values)
        finally:
            wb.close()
        columns = [str(v or '').strip() for v in values[0]] if values else []
        rows = [dict(zip(columns, ('' if v is None else str(v) for v in r))) for r in values[1:]
                if any(v not in (None, '') for v in r)]
    else:
        text, _enc = read_text_file(path)
        if text.lstrip().startswith('****'):
            return parse_iramuteq(text.lstrip('﻿'))
        from io import StringIO
        first_line = text.split('\n', 1)[0]
        delimiter = None
        for candidate in ('\t', ';', ','):
            try:
                header = next(csv.reader([first_line], delimiter=candidate))
            except csv.Error:
                continue
            if any(c.strip().casefold() in ('texto', 'text', 'corpus') for c in header):
                delimiter = candidate; break
        if delimiter is None:
            if path.suffix.lower() in ('.txt', '.tsv'):
                return ['ID', 'Texto'], [{'ID': '001', 'Texto': text}]
            try:
                delimiter = csv.Sniffer().sniff(text[:16384], delimiters=';\t,').delimiter
            except csv.Error:
                raise ValueError('Não foi possível reconhecer o delimitador da tabela.')
        reader = csv.DictReader(StringIO(text), delimiter=delimiter)
        columns = [c.strip() for c in reader.fieldnames or []]
        rows = []
        for line, r in enumerate(reader, 2):
            if None in r or any(v is None for v in r.values()):
                raise ValueError(f'Linha lógica {line}: número de campos diferente do cabeçalho.')
            rows.append(dict(zip(columns, r.values())))
    if not columns or len(set(columns)) != len(columns) or any(not c for c in columns):
        raise ValueError('Os cabeçalhos devem ser preenchidos e únicos.')
    if UID in columns:
        raise ValueError(f'A coluna {UID} é reservada pelo GraphoriText.')
    text_column = next((c for c in columns if c.lower() in ('texto', 'text', 'corpus')), None)
    if text_column is None:
        raise ValueError('A tabela deve conter uma coluna Texto, text ou corpus. Use "Importar material" para escolher outra coluna.')
    columns = ['Texto' if c == text_column else c for c in columns]
    for r in rows:
        r['Texto'] = str(r.pop(text_column, '') or '')
    id_column = next((c for c in columns if c.casefold() == 'id'), None)
    if id_column and id_column != 'ID':
        columns = ['ID' if c == id_column else c for c in columns]
        for r in rows:
            r['ID'] = r.pop(id_column)
    if 'ID' not in columns:
        columns.insert(0, 'ID')
        for i, r in enumerate(rows):
            r['ID'] = str(i + 1).zfill(3)
    validate_ids(rows)
    return columns, rows


def validate_ids(rows):
    ids = [str(r.get('ID', '')) for r in rows]
    empty = [i + 1 for i, x in enumerate(ids) if not x.strip()]
    counts = Counter(ids)
    dup = sorted(x for x, n in counts.items() if x.strip() and n > 1)
    if empty or dup:
        detail = []
        if empty:
            detail.append('linhas sem ID: ' + ', '.join(map(str, empty[:20])))
        if dup:
            detail.append('IDs repetidos: ' + ', '.join(dup[:20]))
        raise ValueError('IDs vazios ou duplicados: corrija a identificação antes de importar. Nenhum ID foi renumerado. (' + '; '.join(detail) + ')')
