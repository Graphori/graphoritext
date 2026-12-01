"""Normalização controlada (variantes, possíveis erros, aglutinações).

Decisões desta implementação, cada uma coberta por teste:

1. Acentos preservados. Uma versão anterior convertia todo o corpus para ASCII minúsculo
   sem pontuação antes de detectar e ao exportar (``saúde`` → ``saude``), uma
   transformação irreversível e silenciosa. Aqui as formas são comparadas em
   NFC minúsculo e só as regras aceitas alteram o texto, palavra a palavra.
2. Variantes de acentuação passam a ser uma categoria própria (``saude`` /
   ``saúde``), em vez de desaparecerem na conversão para ASCII.
3. Gênero sem encadeamento. A origem unia singular/plural e masculino/feminino
   num mesmo grupo transitivo, juntando p.ex. casa/casas/caso/casos. Agora
   número (plural) forma grupos; gênero gera apenas pares, marcados como
   evidência fraca.
4. IDs estáveis das sugestões (hash de categoria+forma), em vez da posição na
   lista — o retorno do NotebookLM continua válido após nova detecção.
5. Validação das regras antes de aplicar: destino deve ser uma única forma,
   sem cadeias (a→b e b→c) nem conflitos.

Nenhuma sugestão é aplicada sem decisão do pesquisador. Normalização,
lematização e exclusão de termos são operações distintas; esta etapa apenas
substitui formas inteiras e nunca exclui palavras.
"""
import hashlib
import unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher

from core import Cancelled
from preparation import WORD_RE, SEPARATOR, encode_corpus, is_functional

DEFAULT_PARAMS = dict(min_freq_correta=5, max_freq_erro=2, min_sim_erro=0.85, max_freq_raro=2, min_freq_bigram=3)
CATEGORIES = ['Possível erro (OCR/digitação)', 'Aglutinação', 'Variante gráfica', 'Variante de acentuação',
              'Variante de número', 'Variante de gênero (evidência fraca)', 'Termo raro']
DECISIONS = ('Pendente', 'Aplicar', 'Manter')
COLUMNS = ['Decisão', 'Categoria', 'Forma', 'Destino sugerido', 'Destino final', 'Frequência', 'Textos',
           'Evidência', 'Triagem externa', 'Justificativa', 'ID']


def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def suggestion_id(category, form):
    return 'N' + hashlib.sha1(f'{category}|{form}'.encode('utf-8')).hexdigest()[:10]


def make(category, form, target, freq, texts, evidence):
    return {'ID': suggestion_id(category, form), 'Decisão': 'Pendente', 'Categoria': category, 'Forma': form,
            'Destino sugerido': target, 'Destino final': '', 'Frequência': freq, 'Textos': texts,
            'Evidência': evidence, 'Triagem externa': '', 'Justificativa': ''}


def destination(s):
    return (s.get('Destino final') or '').strip() or s.get('Destino sugerido', '')


def _chk(cancel, i=0):
    if cancel is not None and i % 200 == 0 and cancel():
        raise Cancelled('Detecção cancelada. Nenhum dado foi alterado.')


def plural_bases(w, lang='pt'):
    """Possíveis singulares de ``w`` conforme o idioma ('pt', 'en' ou 'pt-en')."""
    c = []
    if 'en' in lang:
        if w.endswith('ies') and len(w) > 4: c.append(w[:-3] + 'y')
        if w.endswith(('ches', 'shes', 'xes', 'sses')) and len(w) > 5: c.append(w[:-2])
        if w.endswith('s') and not w.endswith('ss') and len(w) > 3: c.append(w[:-1])
    if 'pt' not in lang:
        return c
    if w.endswith('ões') and len(w) > 5: c.append(w[:-3] + 'ão')
    if w.endswith('ães') and len(w) > 5: c.append(w[:-3] + 'ão')
    if w.endswith('ens') and len(w) > 5: c.append(w[:-3] + 'em')
    if w.endswith('is') and len(w) > 5: c.append(w[:-2] + 'l')
    if w.endswith('s') and len(w) > 4: c.append(w[:-1])
    return c


def morphological_pair(a, b, lang='pt'):
    """Pares explicados por número/gênero não são tratados como erro de digitação."""
    if b in plural_bases(a, lang) or a in plural_bases(b, lang):
        return True
    for x, y in (('a', 'o'), ('as', 'os')):
        if (a.endswith(x) and a[:-len(x)] + y == b) or (b.endswith(x) and b[:-len(x)] + y == a):
            return True
    return False


def _similar_frequent(F, min_ok, max_err, lim, cancel=None):
    """Para cada forma rara, a forma frequente mais semelhante (SequenceMatcher >= lim).

    O limite superior da semelhança (caracteres em comum) descarta a maioria dos pares antes do
    SequenceMatcher; com numpy esse limite é calculado de uma vez para todas as formas frequentes.
    O resultado é idêntico ao da comparação par a par: maior semelhança e, no empate, a forma
    lexicograficamente maior.
    """
    freq_words = [w for w, n in F.items() if n >= min_ok and len(w) >= 4 and '_' not in w]
    rare = [w for w, n in F.items() if n <= max_err and len(w) >= 4 and '_' not in w]
    try:
        import numpy as np
    except ImportError:
        np = None
    by_len = defaultdict(list)
    for w in freq_words:
        by_len[len(w)].append(w)
    if np is not None:
        alpha = {ch: i for i, ch in enumerate(sorted({ch for w in freq_words for ch in w}))}
        groups = {}

        def group(L):
            if L not in groups:
                ws = [w for dl in (-2, -1, 0, 1, 2) for w in by_len.get(L + dl, ())]
                M = np.zeros((len(ws), max(1, len(alpha))), dtype=np.uint8)
                for i, w in enumerate(ws):
                    for ch, c in Counter(w).items():
                        M[i, alpha[ch]] = min(c, 255)
                groups[L] = (ws, M, np.array([len(w) for w in ws], dtype=np.float64))
            return groups[L]
    for k, raro in enumerate(rare):
        _chk(cancel, k)
        best, best_w = 0.0, None
        cr = Counter(raro)
        if np is not None:
            ws, M, lens = group(len(raro))
            if not ws:
                continue
            cols = [(alpha[ch], c) for ch, c in cr.items() if ch in alpha]
            if cols:
                idx = [a for a, _ in cols]; cnt = np.array([c for _, c in cols], dtype=np.uint8)
                shared = np.minimum(M[:, idx], cnt).sum(axis=1, dtype=np.float64)
            else:
                shared = np.zeros(len(ws))
            upper = 2.0 * shared / (len(raro) + lens)
            cand = np.nonzero(upper >= lim)[0]
            for i in cand[np.argsort(-upper[cand], kind='stable')]:
                if upper[i] < best:
                    break
                f = ws[i]
                if f == raro:
                    continue
                sim = SequenceMatcher(None, raro, f).ratio()
                if sim > best or (sim == best and best_w is not None and f > best_w):
                    best, best_w = sim, f
        else:
            for dl in (-2, -1, 0, 1, 2):
                for f in by_len.get(len(raro) + dl, ()):
                    if f == raro:
                        continue
                    upper = 2.0 * sum(min(c, f.count(ch)) for ch, c in cr.items()) / (len(raro) + len(f))
                    if upper < best or upper < lim:
                        continue
                    sim = SequenceMatcher(None, raro, f).ratio()
                    if sim > best or (sim == best and best_w is not None and f > best_w):
                        best, best_w = sim, f
        if best_w is not None:
            yield raro, best, best_w


def detect(rows, params=None, progress=None, cancel=None):
    p = dict(DEFAULT_PARAMS); p.update(params or {})
    lang = p.get('language') or 'pt'  # regras de número, gênero e acento dependem do idioma
    words, docs = encode_corpus(rows, (lambda v: progress(int(v * 0.5))) if progress else None, cancel, share=40)
    freq = Counter(); doc_freq = Counter()
    for seq in docs:
        freq.update(seq); doc_freq.update(set(seq))
    freq.pop(SEPARATOR, None); doc_freq.pop(SEPARATOR, None)
    F = {words[i]: n for i, n in freq.items()}
    D = {words[i]: n for i, n in doc_freq.items()}
    out = []

    def rep(v, msg):
        if progress:
            progress(v)

    # 1) Possível erro: forma rara muito semelhante a uma forma frequente.
    rep(22, 'Possíveis erros')
    min_ok = int(p['min_freq_correta']); max_err = int(p['max_freq_erro']); lim = float(p['min_sim_erro'])
    flagged = set()
    for k, (raro, best, best_w) in enumerate(_similar_frequent(F, min_ok, max_err, lim, cancel)):
        if best_w is not None and best >= lim:
            # Variantes só de acento ou de número/gênero têm categoria própria.
            if strip_accents(raro) == strip_accents(best_w) or morphological_pair(raro, best_w, lang):
                continue
            out.append(make(CATEGORIES[0], raro, best_w, F[raro], D[raro], f'similaridade={best:.2f} com forma frequente ({F[best_w]} ocorrências)'))
            flagged.add(raro)

    # 2) Aglutinação: forma colada rara = duas palavras frequentes adjacentes.
    rep(40, 'Aglutinações')
    limite_colada = max(3, max_err * 2)
    afixos = {'mente', 'ção', 'ções', 'dade', 'idades', 'ismo', 'ista', 'istas', 'ando', 'endo', 'indo', 'cao', 'coes'}
    pares = {}
    for w, n in F.items():
        if n > limite_colada or len(w) < 6 or '_' in w or '-' in w:
            continue
        for cut in range(3, len(w) - 2):
            a, b = w[:cut], w[cut:]
            if a in afixos or b in afixos:
                continue
            if F.get(a, 0) >= min_ok and F.get(b, 0) >= min_ok:
                pares[(a, b)] = w
    if pares:
        idx = {w: i for i, w in enumerate(words)}
        alvo = {(idx[a], idx[b]): (a, b) for a, b in pares}
        big = Counter()
        for k, seq in enumerate(docs):
            _chk(cancel, k)
            big.update(g for g in zip(seq, seq[1:]) if g in alvo)
        vistos = set()
        for g, n in big.items():
            a, b = alvo[g]; colado = pares[(a, b)]
            if n < int(p['min_freq_bigram']) or colado in vistos:
                continue
            vistos.add(colado)
            out.append(make(CATEGORIES[1], colado, f'{a}_{b}', F[colado], D[colado], f"forma colada rara; '{a} {b}' ocorre {n} vez(es)"))
            flagged.add(colado)

    # 3) Variantes gráficas: separado / junto / hífen / sublinhado.
    rep(55, 'Variantes gráficas')
    compact = lambda s: s.replace('-', '').replace('_', '').replace(' ', '')
    compactas = {}
    for w in F:
        c = compact(w)
        if len(c) >= 6:
            compactas.setdefault(c, set()).add(w)
    prefixes = set()
    for c in compactas:
        for i in range(3, len(c) + 1):
            prefixes.add(c[:i])
    grupos = defaultdict(set)
    for c, formas in compactas.items():
        if len(formas) > 1 or any(('-' in f or '_' in f) for f in formas):
            grupos[c].update(formas)
    spaced = Counter(); spaced_docs = defaultdict(set)
    simples = [('_' not in w and '-' not in w and len(w) >= 3) for w in words]
    for d, seq in enumerate(docs):
        _chk(cancel, d)
        n = len(seq)
        for i in range(n):
            a = seq[i]
            if a == SEPARATOR or not simples[a]:
                continue
            acc = words[a]
            if acc not in prefixes:
                continue
            for j in range(i + 1, min(n, i + 4)):
                b = seq[j]
                if b == SEPARATOR or not simples[b]:
                    break
                acc += words[b]
                if acc not in prefixes:
                    break
                if acc in compactas:
                    form = ' '.join(words[x] for x in seq[i:j + 1])
                    spaced[form] += 1; spaced_docs[form].add(d); grupos[acc].add(form)
    graf_dest = {}
    for c, formas in sorted(grupos.items()):
        if len(formas) < 2:
            continue
        divididas = [f for f in formas if any(ch in f for ch in ' _-')]
        if not divididas:
            continue
        destino = sorted(divididas, key=lambda f: (-len(f.replace('-', ' ').replace('_', ' ').split()), f))[0]
        destino = destino.replace(' ', '_').replace('-', '_')
        descricao = ', '.join(sorted(formas))
        for f in sorted(formas):
            if f == destino:
                continue
            fr = F.get(f, spaced.get(f, 0)); tx = D.get(f, len(spaced_docs.get(f, ())))
            if fr:
                out.append(make(CATEGORIES[2], f, destino, fr, tx, f'grupo gráfico "{c}": {descricao}; confirmar equivalência no contexto'))
                graf_dest[f] = destino; flagged.add(f)

    # 4) Variantes de acentuação (nova categoria).
    rep(68, 'Acentuação')
    por_chave = defaultdict(list)
    for w in (F if 'pt' in lang else ()):  # acentuação: só faz sentido em português
        if '_' not in w and len(w) >= 3:
            por_chave[strip_accents(w)].append(w)
    for chave, formas in por_chave.items():
        if len(formas) < 2:
            continue
        canon = sorted(formas, key=lambda w: (-F[w], -sum(1 for ch in unicodedata.normalize('NFD', w) if unicodedata.category(ch) == 'Mn'), w))[0]
        for f in formas:
            if f != canon and f not in flagged:
                out.append(make(CATEGORIES[3], f, canon, F[f], D[f], f'mesma grafia sem acentos ("{chave}"); forma mais frequente: {canon} ({F[canon]})'))
                flagged.add(f)

    # 5) Número (grupos) e gênero (pares, sem encadeamento).
    rep(78, 'Variantes morfológicas')
    bases = [w for w in F if len(w) >= 4 and '_' not in w and not is_functional(w)]
    bset = set(bases)
    parent = {w: w for w in bases}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x

    for w in bases:
        for b in plural_bases(w, lang):
            if b in bset and b != w:
                ra, rb = find(w), find(b)
                if ra != rb:
                    parent[rb] = ra
    grupos_n = defaultdict(list)
    for w in bases:
        grupos_n[find(w)].append(w)
    for membros in grupos_n.values():
        if len(membros) < 2:
            continue
        canon = sorted(membros, key=lambda t: (-F[t], len(t), t))[0]
        for t in membros:
            if t != canon and t not in flagged:
                out.append(make(CATEGORIES[4], t, canon, F[t], D[t], f'singular/plural; grupo: {", ".join(sorted(membros))}'))
                flagged.add(t)
    for w in (bases if 'pt' in lang else ()):  # gênero gramatical: só português
        for suf_a, suf_b in (('a', 'o'), ('as', 'os')):
            if w.endswith(suf_a) and len(w) > 4:
                other = w[:-len(suf_a)] + suf_b
                if other in bset and w not in flagged:
                    menor, maior = sorted((w, other), key=lambda t: (F[t], t))
                    if menor in flagged:
                        continue
                    out.append(make(CATEGORIES[5], menor, maior, F[menor], D[menor],
                                    'possível par masculino/feminino; NÃO implica mesma referência (ex.: casa/caso). Revisar no contexto'))
                    flagged.add(menor)

    # 6) Termos raros sem par semelhante: o pesquisador decide.
    rep(88, 'Termos raros')
    for w, n in F.items():
        if n <= int(p['max_freq_raro']) and len(w) >= 4 and w not in flagged and '_' not in w:
            out.append(make(CATEGORIES[6], w, w, n, D[w], f'frequência muito baixa ({n}); conferir se é termo correto, nome próprio ou erro sem correção evidente'))

    # Alinha destinos que apontam para formas de um grupo gráfico (como na origem).
    for s in out:
        if s['Categoria'] != CATEGORIES[2] and s['Destino sugerido'] in graf_dest:
            s['Destino sugerido'] = graf_dest[s['Destino sugerido']]
            s['Evidência'] += '; destino alinhado ao grupo gráfico'
    order = {c: i for i, c in enumerate(CATEGORIES)}
    out.sort(key=lambda s: (order[s['Categoria']], -s['Frequência'], s['Forma']))
    rep(100, 'Concluído')
    return out


def merge_previous(new, old):
    """Preserva decisões, destinos editados, notas e triagem de uma detecção anterior."""
    prev = {s['ID']: s for s in old}
    for s in new:
        o = prev.get(s['ID'])
        if o:
            for k in ('Decisão', 'Destino final', 'Justificativa', 'Triagem externa'):
                s[k] = o.get(k, s[k])
    return new


def validate_rules(suggestions):
    """Retorna (regras, erros). Regras: decisões 'Aplicar'."""
    rules = []; errors = []; by_form = {}
    for s in suggestions:
        if s.get('Decisão') != 'Aplicar':
            continue
        form = ' '.join(unicodedata.normalize('NFC', s['Forma']).lower().split())
        dest = unicodedata.normalize('NFC', destination(s)).lower().strip().replace(' ', '_')
        if not dest or not WORD_RE.fullmatch(dest):
            errors.append(f'{s["ID"]} ({form}): destino "{destination(s)}" não é uma forma única (use letras e sublinhado).'); continue
        if dest == form.replace(' ', '_') and ' ' not in form:
            continue  # nada a substituir
        if form in by_form and by_form[form] != dest:
            errors.append(f'Forma "{form}" com destinos diferentes: {by_form[form]} e {dest}.'); continue
        by_form[form] = dest
        rules.append(dict(ID=s['ID'], Forma=form, Destino=dest, Categoria=s['Categoria']))
    for r in rules:
        if r['Destino'] in by_form and by_form[r['Destino']] != r['Destino']:
            errors.append(f'Cadeia de substituições: {r["Forma"]} → {r["Destino"]} → {by_form[r["Destino"]]}. '
                          f'Aponte {r["Forma"]} diretamente para o destino final.')
    return rules, errors


def apply_rules(rows, rules, progress=None, cancel=None):
    """Substitui formas inteiras (uma ou mais palavras separadas só por espaço)."""
    trie = {}
    for r in rules:
        node = trie
        for w in r['Forma'].split():
            node = node.setdefault(w, {})
        node[''] = r['Destino']
    out = []; counts = Counter(); docs = Counter(); total = max(1, len(rows))
    for d, row in enumerate(rows):
        if cancel is not None and d % 20 == 0 and cancel():
            raise Cancelled('Aplicação cancelada. Nenhum dado foi alterado.')
        text = unicodedata.normalize('NFC', str(row.get('Texto', '')))
        ms = list(WORD_RE.finditer(text)); parts = []; cur = 0; i = 0; local = Counter()
        while i < len(ms):
            node = trie; j = i; best = None
            while j < len(ms):
                if j > i and not text[ms[j - 1].end():ms[j].start()].isspace():
                    break
                w = ms[j].group(0).lower()
                if w not in node:
                    break
                node = node[w]; j += 1
                if '' in node:
                    best = (j, node[''])
            if best:
                end, dest = best
                parts.append(text[cur:ms[i].start()]); parts.append(dest); cur = ms[end - 1].end()
                local[' '.join(m.group(0).lower() for m in ms[i:end])] += 1; i = end
            else:
                i += 1
        if parts:
            parts.append(text[cur:]); text = ''.join(parts)
        out.append(dict(row, Texto=text)); counts.update(local); docs.update(local.keys())
        if progress:
            progress(int(100 * (d + 1) / total))
    applied = [dict(r, Ocorrências=counts[r['Forma']], Textos=docs[r['Forma']]) for r in rules]
    return dict(rows=out, rules=applied,
                method='Substituição de formas inteiras aceitas pelo pesquisador; maiúsculas ignoradas na comparação; '
                       'acentos exatos; compostos com sublinhado são atômicos; uma passagem (sem cadeias)')
