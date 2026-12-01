"""Compostos revisáveis e aplicação controlada, sem remover palavras.

Critérios (documentados no manual):
* Fronteiras: um composto é uma sequência contígua de palavras separadas
  apenas por espaços/quebras de linha. Pontuação, números e outros sinais
  interrompem a sequência (não se atravessa vírgula, ponto etc.).
* Maiúsculas: comparação sem distinção de maiúsculas; o resultado é escrito em
  minúsculas com sublinhado (``saúde_da_família``).
* Acentos: comparação exata em Unicode NFC (``saude`` ≠ ``saúde``). Variantes de
  acentuação são tratadas na etapa de normalização, não aqui.
* Flexões: não há lematização; ``saúde da família`` e ``saúdes da família`` são
  termos diferentes e precisam ser confirmados separadamente.
* Sobreposições: em cada posição prevalece o composto confirmado mais longo;
  a leitura segue da esquerda para a direita, sem reaproveitar palavras.
* Repetibilidade: palavras já unidas por sublinhado são uma única forma e não
  são transformadas de novo; aplicar a mesma lista duas vezes não muda o texto.
* Sugestões: sequências de 2–5 palavras com recorrência mínima (padrão 3) que
  não começam nem terminam por termo funcional. Recorrência é sugestão, não
  prova de unidade semântica.
"""
import re
import unicodedata
from array import array
from collections import Counter

from core import Cancelled

WORD_RE = re.compile(r"[^\W\d_]+(?:[_’-][^\W\d_]+)*", re.UNICODE)
FUNCTIONAL_GROUPS = {
    'Artigos/determinantes': 'a as o os um uma uns umas',
    'Preposições/contrações': 'de da das do dos em na nas no nos por pelo pela pelos pelas para pra pro ao aos à às com sem sob sobre entre até num numa nuns numas dum duma',
    'Pronomes/demonstrativos': 'esse essa esses essas este esta estes estas aquele aquela aqueles aquelas isso isto aquilo desse dessa desses dessas deste desta destes destas daquele daquela daqueles daquelas nesse nessa nesses nessas neste nesta nestes nestas seu sua seus suas meu minha meus minhas nosso nossa nossos nossas',
    'Conjunções/relativos': 'e ou que porque pois como se quando enquanto cujo cuja cujos cujas mas porém',
}
FUNCTIONAL = {word: group for group, words in FUNCTIONAL_GROUPS.items() for word in words.split()}
SEPARATOR = -1


def term_category(word):
    # Compostos confirmados (inclusive com de/da) nunca são quebrados ou descartados.
    if '_' in word:
        return 'Termo composto (palavras unidas por _)'
    group = FUNCTIONAL.get(word)
    return f'Palavra funcional — {group.lower()}' if group else 'Palavra de conteúdo'


def is_functional(word):
    return '_' not in word and word in FUNCTIONAL


def normalize_phrase(phrase):
    phrase = ' '.join(unicodedata.normalize('NFC', phrase).lower().replace('_', ' ').split())
    found = [m.group(0) for m in WORD_RE.finditer(phrase)]
    if len(found) < 2 or ' '.join(found) != phrase:
        raise ValueError('Informe duas ou mais palavras separadas por espaços, sem pontuação. Sublinhados também são aceitos como separadores.')
    return phrase


def _check(cancel):
    if cancel is not None and cancel():
        raise Cancelled('Operação cancelada. Nenhum dado foi alterado.')


def encode_corpus(rows, progress=None, cancel=None, share=40):
    """Converte os textos em vetores de inteiros (memória ~4 bytes/palavra).

    SEPARATOR marca pontuação/sinais entre palavras e o fim de cada texto.
    """
    vocab = {}; words = []; docs = []
    total = max(1, len(rows))
    for i, row in enumerate(rows):
        text = unicodedata.normalize('NFC', str(row.get('Texto', ''))).lower()
        seq = array('i'); last = None
        for m in WORD_RE.finditer(text):
            if last is not None and not text[last:m.start()].isspace():
                seq.append(SEPARATOR)
            w = m.group(0)
            idx = vocab.get(w)
            if idx is None:
                idx = vocab[w] = len(words); words.append(w)
            seq.append(idx); last = m.end()
        seq.append(SEPARATOR)
        docs.append(seq)
        if i % 20 == 0:
            _check(cancel)
        if progress:
            progress(int(share * (i + 1) / total))
    return words, docs


def scan_compounds(rows, min_frequency=3, max_words=5, limit=None, progress=None, cancel=None):
    """Varre todos os textos por níveis (2, 3, … max_words palavras).

    Poda a priori: uma sequência de n palavras só pode atingir a recorrência
    mínima se suas sub-sequências de n-1 palavras (início e fim) também a
    atingirem. Assim os níveis superiores contam apenas extensões viáveis em
    vez de todas as sequências de 2–5 palavras ao mesmo tempo. O resultado é
    idêntico ao da varredura exaustiva da versão 0.4 (verificado em teste).
    """
    min_frequency = max(2, int(min_frequency))
    words, docs = encode_corpus(rows, progress, cancel)
    func = {i for i, w in enumerate(words) if is_functional(w)}
    bad = {i for i, w in enumerate(words) if '_' in w} | {SEPARATOR}
    unigram = Counter()
    for seq in docs:
        unigram.update(seq)
    total_tokens = sum(n for k, n in unigram.items() if k != SEPARATOR)
    frequent_prev = None
    eligible = []
    for size in range(2, max_words + 1):
        counts = Counter(); doc_counts = Counter()
        for d, seq in enumerate(docs):
            if d % 20 == 0:
                _check(cancel)
            n = len(seq)
            if n < size:
                continue
            grams = zip(*(seq[k:] for k in range(size)))
            if frequent_prev is None:
                local = Counter(g for g in grams if g[0] not in bad and g[1] not in bad)
            else:
                local = Counter(g for g in grams if g[:-1] in frequent_prev and g[1:] in frequent_prev)
            counts.update(local); doc_counts.update(local.keys())
        frequent = {g for g, c in counts.items() if c >= min_frequency}
        for g in frequent:
            if g[0] in func or g[-1] in func:
                continue
            eligible.append((g, counts[g], doc_counts[g]))
        if progress:
            progress(40 + int(55 * (size - 1) / (max_words - 1)))
        if not frequent:
            break
        frequent_prev = frequent
    eligible.sort(key=lambda item: (-item[1], -len(item[0]), [words[i] for i in item[0]]))
    candidates = []
    for g, n, docs_n in eligible:
        term = ' '.join(words[i] for i in g)
        pmi = dice = None
        if len(g) == 2:
            import math
            fa, fb = unigram[g[0]], unigram[g[1]]
            pmi = round(math.log2(n * total_tokens / max(1, fa * fb)), 3)
            dice = round(2 * n / max(1, fa + fb), 3)
        candidates.append(dict(Termo=term, Ocorrências=n, Textos=docs_n, PMI=pmi, Dice=dice,
                               Confirmado=False, Origem='Sugestão por recorrência'))
    if progress:
        progress(100)
    shown = candidates if limit is None else candidates[:limit]
    return dict(candidates=shown, total_candidates=len(candidates), limit=limit, min_frequency=min_frequency,
                max_words=max_words, texts_scanned=len(rows), tokens=total_tokens)


def compile_terms(phrases):
    trie = {}
    for phrase in phrases:
        phrase = normalize_phrase(phrase); node = trie
        for word in phrase.split():
            node = node.setdefault(word, {})
        node[''] = phrase.replace(' ', '_')
    return trie


def apply_compounds(rows, phrases, progress=None, cancel=None):
    trie = compile_terms(phrases); out = []; replacements = Counter(); doc_counts = Counter()
    total = max(1, len(rows))
    for doc, row in enumerate(rows):
        if doc % 20 == 0:
            _check(cancel)
        original = unicodedata.normalize('NFC', str(row.get('Texto', '')))
        matches = list(WORD_RE.finditer(original)); parts = []; cursor = 0; i = 0; local = Counter()
        while i < len(matches):
            node = trie; j = i; best = None
            while j < len(matches):
                if j > i and not original[matches[j - 1].end():matches[j].start()].isspace():
                    break
                word = matches[j].group(0).lower()
                if word not in node:
                    break
                node = node[word]; j += 1
                if '' in node:
                    best = (j, node[''])
            if best:
                end, label = best
                parts.append(original[cursor:matches[i].start()]); parts.append(label)
                cursor = matches[end - 1].end(); local[label] += 1; i = end
            else:
                i += 1
        if parts:
            parts.append(original[cursor:]); text = ''.join(parts)
        else:
            text = original
        out.append(dict(row, Texto=text)); replacements.update(local); doc_counts.update(local.keys())
        if progress:
            progress(int(100 * (doc + 1) / total))
    reps = []
    for p in phrases:
        norm = normalize_phrase(p); form = norm.replace(' ', '_')
        reps.append(dict(Termo=norm, Forma=form, Ocorrências=replacements[form], Textos=doc_counts[form]))
    return dict(rows=out, replacements=reps,
                method='Compostos confirmados unidos por sublinhado; fronteira = apenas espaços; maiúsculas ignoradas; '
                       'acentos exatos (NFC); precedência do termo mais longo; sem remoção de palavras; idempotente')


def phrase_regex(phrase):
    words = phrase.replace('_', ' ').split()
    return re.compile(r'(?<![^\W_])' + r'\s+'.join(re.escape(w) for w in words) + r'(?![^\W_])', re.IGNORECASE)


def contexts(rows, phrase, limit=200, width=70, cancel=None):
    """Concordância (KWIC) no texto integral: ocorrências, distribuição por texto."""
    rx = phrase_regex(unicodedata.normalize('NFC', phrase))
    hits = []; per_text = Counter(); total = 0
    for i, row in enumerate(rows):
        if i % 50 == 0:
            _check(cancel)
        text = unicodedata.normalize('NFC', str(row.get('Texto', '')))
        for m in rx.finditer(text):
            total += 1; per_text[str(row.get('ID', ''))] += 1
            if len(hits) < limit:
                left = ' '.join(text[max(0, m.start() - width):m.start()].split())
                right = ' '.join(text[m.end():m.end() + width].split())
                hits.append(dict(ID=row.get('ID', ''), Esquerda=left, Ocorrência=m.group(0), Direita=right, Posição=m.start()))
    return dict(hits=hits, total=total, texts=len(per_text), distribution=per_text)


def existing_compounds(rows, limit=500):
    """Formas já unidas por sublinhado (corpus previamente preparado)."""
    count = Counter()
    for row in rows:
        for m in WORD_RE.finditer(unicodedata.normalize('NFC', str(row.get('Texto', ''))).lower()):
            if '_' in m.group(0):
                count[m.group(0)] += 1
    return count.most_common(limit), sum(count.values())
