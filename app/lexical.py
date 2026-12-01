"""Análises lexicais no estilo do IRaMuTeQ (método próprio do GraphoriText, documentado).

Estatísticas textuais
    Textos, ocorrências, formas, hápax e a distribuição de frequências (Zipf: posição × frequência).

CHD — Classificação Hierárquica Descendente (método de Reinert)
    Unidade: segmentos de texto (ST) de ~``size`` palavras (mesma segmentação da similitude).
    Formas ativas: termos selecionados presentes em pelo menos ``min_freq`` ST (até ``max_forms``,
    as mais frequentes). Matriz ST × formas de presença/ausência; ST sem forma ativa ficam fora.
    Partindo de todos os ST, a maior classe é dividida em duas, repetidamente, até ``classes``
    classes terminais. Cada divisão: (1) AFC da submatriz da classe e ordenação dos ST pelo 1º
    fator; (2) corte que maximiza o χ² da tabela 2 × formas; (3) realocação de ST de um lado para o
    outro enquanto o χ² aumenta. Classes com menos de ``min_class`` ST não são mantidas: seus ST
    ficam "não classificados" (como no IRaMuTeQ, informa-se o % de ST classificados).
    Perfil de cada classe: χ² (1 g.l., com sinal) de cada forma, presença na classe × fora dela.
    Segmentos típicos: soma do χ² positivo das formas do ST na classe.
    AFC da CHD: análise de correspondência da tabela classes × formas mais associadas.
    Inspirado no método de Reinert (Alceste) tal como descrito para o IRaMuTeQ; não há
    equivalência numérica declarada com o IRaMuTeQ.

Especificidades e AFC
    Para uma variável: tabela formas × modalidades (ocorrências). Especificidade de Lafon: modelo
    hipergeométrico — +log10(p) de sobre-representação (positivo) ou de sub-representação
    (negativo). AFC da tabela formas × modalidades.

Todas as rotinas são determinísticas (mesma entrada → mesmo resultado).
"""
import math
from collections import Counter, defaultdict

import numpy as np

import analysis as A
from core import Cancelled, TOKEN_RE


def _chk(cancel):
    if cancel is not None and cancel():
        raise Cancelled('Análise cancelada. Nenhum resultado foi registrado.')


def chi2_p(chi2):
    """p de um χ² com 1 grau de liberdade."""
    return math.erfc(math.sqrt(max(chi2, 0.0) / 2.0))


def p_text(p):
    """p como o IRaMuTeQ mostra: '< 0,0001' para valores muito pequenos."""
    return '< 0,0001' if p < 0.0001 else f'{p:.4f}'.replace('.', ',')


def chi2_2x2(a, b, c, d):
    """χ² com sinal: positivo quando a (na classe, com a forma) supera o esperado."""
    n = a + b + c + d; den = (a + b) * (c + d) * (a + c) * (b + d)
    if not den:
        return 0.0
    x = n * (a * d - b * c) ** 2 / den
    return x if a * n >= (a + b) * (a + c) else -x


# ------------------------------------------------------------ estatísticas
def text_stats(rows, progress=None, cancel=None):
    freq = Counter(); per_text = []
    for i, r in enumerate(rows):
        if i % 20 == 0:
            _chk(cancel)
        tk = TOKEN_RE.findall(str(r.get('Texto', '')).lower()); freq.update(tk); per_text.append(len(tk))
    occ = sum(freq.values()); forms = len(freq); hapax = sum(1 for v in freq.values() if v == 1)
    ranked = freq.most_common()
    # Zipf: pontos distribuídos em escala logarítmica (o gráfico não precisa de todas as formas)
    pts = []; last = 0
    for k in sorted({int(round(10 ** (j / 40))) for j in range(0, int(40 * math.log10(max(1, forms))) + 1)}):
        if 1 <= k <= forms and k != last:
            pts.append([k, ranked[k - 1][1]]); last = k
    summary = [
        dict(Medida='Textos', Valor=len(rows)),
        dict(Medida='Ocorrências (palavras)', Valor=occ),
        dict(Medida='Formas distintas', Valor=forms),
        dict(Medida='Hápax (formas com 1 ocorrência)', Valor=hapax),
        dict(Medida='Hápax (% das formas)', Valor=round(100 * hapax / forms, 2) if forms else 0),
        dict(Medida='Hápax (% das ocorrências)', Valor=round(100 * hapax / occ, 2) if occ else 0),
        dict(Medida='Média de ocorrências por texto', Valor=round(occ / len(rows), 2) if rows else 0),
        dict(Medida='Maior frequência', Valor=ranked[0][1] if ranked else 0),
    ]
    if progress:
        progress(100)
    top = [dict(Posição=i + 1, Forma=w, Frequência=n) for i, (w, n) in enumerate(ranked[:2000])]
    return dict(summary=summary, zipf=pts, top=top, parameters=dict(textos=len(rows)))


# ------------------------------------------------------- matriz esparsa (CSR)
class CSR:
    """Matriz binária ST × formas em formato CSR (só numpy)."""

    def __init__(self, lists, ncols):
        lens = np.fromiter((len(x) for x in lists), dtype=np.int64, count=len(lists))
        self.indptr = np.concatenate([[0], np.cumsum(lens)]).astype(np.int64)
        self.indices = np.fromiter((j for x in lists for j in x), dtype=np.int64, count=int(lens.sum()))
        self.lens = lens; self.ncols = ncols; self.nrows = len(lists)

    def rows(self, sel):
        """Submatriz com as linhas ``sel`` (índices)."""
        sub = CSR.__new__(CSR); sel = np.asarray(sel, dtype=np.int64)
        lens = self.lens[sel]; starts = self.indptr[sel]
        sub.indptr = np.concatenate([[0], np.cumsum(lens)]).astype(np.int64)
        idx = np.repeat(starts - sub.indptr[:-1], lens) + np.arange(int(lens.sum()), dtype=np.int64)
        sub.indices = self.indices[idx]; sub.lens = lens; sub.ncols = self.ncols; sub.nrows = len(sel)
        return sub

    def dot(self, v):
        """X @ v (v por coluna) → vetor por linha."""
        if not len(self.indices):
            return np.zeros(self.nrows)
        s = np.add.reduceat(v[self.indices], self.indptr[:-1])
        s[self.lens == 0] = 0
        return s

    def tdot(self, z):
        """Xᵀ @ z (z por linha) → vetor por coluna."""
        return np.bincount(self.indices, weights=np.repeat(z, self.lens), minlength=self.ncols)

    def colsum(self, sel=None):
        if sel is None:
            return np.bincount(self.indices, minlength=self.ncols).astype(float)
        return self.rows(sel).colsum()


def first_axis(X, iters=200, seed=7):
    """Coordenadas das linhas no 1º fator da AFC de X (iteração de potência)."""
    r = X.lens.astype(float); c = X.colsum(); N = r.sum()
    if N <= 0 or (c > 0).sum() < 2:
        return np.zeros(X.nrows)
    rr = r / N; cc = c / N
    ic = np.zeros_like(cc); ic[cc > 0] = 1 / np.sqrt(cc[cc > 0]); ir = 1 / np.sqrt(rr)

    def S(v):  # D_r^-1/2 (P - r cᵀ) D_c^-1/2 v
        w = ic * v
        return ir * (X.dot(w) / N - rr * (cc @ w))

    def St(u):
        z = ir * u
        return ic * (X.tdot(z) / N - cc * (rr @ z))
    v = np.random.default_rng(seed).random(len(cc)) * (cc > 0)
    v /= np.linalg.norm(v) or 1
    sigma = 0.0
    for _ in range(iters):
        u = S(v); w = St(u); nw = np.linalg.norm(w)
        if nw == 0:
            break
        w /= nw
        if np.abs(w - v).max() < 1e-9:
            v = w; break
        v = w
    u = S(v); sigma = np.linalg.norm(u)
    if sigma == 0:
        return np.zeros(X.nrows)
    f = ir * u  # = D_r^-1/2 u ; coordenada = f (u já inclui σ)
    if (f ** 3).sum() < 0:  # sinal determinístico
        f = -f
    return f


def _chi2_split(A_, B_, C):
    """χ² da tabela 2 × formas (linhas A e B), vetorizado em A_ (k × p)."""
    RA = A_.sum(axis=-1); RB = B_.sum(axis=-1); N = RA + RB
    ok = C > 0; iC = np.zeros_like(C); iC[ok] = 1 / C[ok]
    with np.errstate(divide='ignore', invalid='ignore'):
        s = (A_ ** 2 @ iC) / RA + (B_ ** 2 @ iC) / RB
        x = N * (s - 1)
    return np.nan_to_num(x, nan=-1.0, neginf=-1.0, posinf=-1.0)


def split(X, members, cancel=None):
    """Divide a classe ``members`` (índices de linhas de X) em duas, maximizando o χ²."""
    sub = X.rows(members); n = sub.nrows
    f = first_axis(sub)
    order = np.argsort(f, kind='stable')
    C = sub.colsum()
    # cortes candidatos: ~200 posições ao longo da ordem do 1º fator
    k = min(n - 1, 200); cuts = np.unique(np.linspace(1, n - 1, k).astype(int))
    bounds = np.concatenate([[0], cuts, [n]])
    chunk = np.zeros((len(bounds) - 1, X.ncols))
    so = sub.rows(order)
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1]
        lo, hi = so.indptr[a], so.indptr[b]
        chunk[i] = np.bincount(so.indices[lo:hi], minlength=X.ncols)
    cum = np.cumsum(chunk, axis=0)[:-1]
    chi = _chi2_split(cum, C - cum, C)
    best = int(np.argmax(chi)); cut = int(cuts[best])
    side = np.zeros(n, dtype=bool); side[order[cut:]] = True   # True = grupo B
    # realocação: move os ST que mais aumentam o χ² enquanto houver ganho
    r = sub.lens.astype(float); ok = C > 0; iC = np.zeros_like(C); iC[ok] = 1 / C[ok]
    prev = None; last_side = side.copy()
    for _ in range(40):
        _chk(cancel)
        TA = sub.colsum(np.nonzero(~side)[0]); TB = C - TA; RA = TA.sum(); RB = TB.sum()
        if RA <= 0 or RB <= 0:
            break
        chi_now = (RA + RB) * ((TA ** 2 @ iC) / RA + (TB ** 2 @ iC) / RB - 1)
        if prev is not None and chi_now <= prev + 1e-9:
            side = last_side; break
        prev = chi_now; last_side = side.copy()
        a = sub.dot(TA * iC); b = sub.dot(TB * iC); q = sub.dot(iC)
        SA = TA ** 2 @ iC; SB = TB ** 2 @ iC; base = SA / RA + SB / RB
        with np.errstate(divide='ignore', invalid='ignore'):
            g_ab = (SA - 2 * a + q) / (RA - r) + (SB + 2 * b + q) / (RB + r) - base   # mover de A para B
            g_ba = (SA + 2 * a + q) / (RA + r) + (SB - 2 * b + q) / (RB - r) - base   # mover de B para A
        gain = np.where(side, g_ba, g_ab); gain = np.nan_to_num(gain, nan=-1, posinf=-1, neginf=-1)
        cand = np.nonzero(gain > 1e-12)[0]
        if not len(cand):
            break
        top = cand[np.argsort(-gain[cand], kind='stable')][:max(1, n // 50)]
        side[top] = ~side[top]
    members = np.asarray(members)
    return members[~side], members[side], float(prev or 0.0)


def chd(rows, terms, size=40, classes=10, min_freq=3, max_forms=3000, min_class=0, progress=None, cancel=None):
    terms = list(dict.fromkeys(terms)); tset = set(terms)
    segs = A.segment_corpus(rows, size, cancel)
    seg_forms = []; pres = Counter()
    for i, s in enumerate(segs):
        if i % 500 == 0:
            _chk(cancel)
        f = sorted(tset.intersection(s['tokens'])); seg_forms.append(f); pres.update(f)
    forms = [t for t in sorted(pres, key=lambda t: (-pres[t], t)) if pres[t] >= min_freq][:max_forms]
    if len(forms) < 3:
        raise ValueError('Formas ativas insuficientes para a CHD (aumente a seleção ou diminua a frequência mínima).')
    fidx = {t: i for i, t in enumerate(forms)}
    lists = [[fidx[t] for t in f if t in fidx] for f in seg_forms]
    active = [i for i, l in enumerate(lists) if l]
    X = CSR([lists[i] for i in active], len(forms))
    n = X.nrows
    if progress:
        progress(10)
    # ---- divisões sucessivas da maior classe
    nodes = {0: dict(id=0, members=np.arange(n), parent=None, children=None, order=None)}
    leaves = [0]; next_id = 1; step = 0
    while len(leaves) < classes:
        _chk(cancel)
        leaf = max(leaves, key=lambda i: (len(nodes[i]['members']), -i))
        mem = nodes[leaf]['members']
        if len(mem) < 4:
            break
        a, b, chi = split(X, mem, cancel)
        if not len(a) or not len(b):
            break
        step += 1
        nodes[leaf].update(children=[next_id, next_id + 1], order=step, chi2=round(chi, 2))
        for j, m in enumerate((a, b)):
            nodes[next_id + j] = dict(id=next_id + j, members=m, parent=leaf, children=None, order=None)
        leaves.remove(leaf); leaves += [next_id, next_id + 1]; next_id += 2
        if progress:
            progress(10 + int(70 * len(leaves) / classes))
    # ---- classes finais (tamanho mínimo)
    mincl = int(min_class) if min_class else max(2, round(n / (2 * classes)))
    final = []; unclassified = 0

    def visit(i):
        nonlocal unclassified
        node = nodes[i]
        if not node['children']:
            if len(node['members']) >= mincl:
                final.append(i)
            else:
                unclassified += len(node['members'])
            return
        for ch in node['children']:
            visit(ch)
    visit(0)
    if len(final) < 2:
        raise ValueError('A CHD não encontrou ao menos duas classes com o tamanho mínimo. Diminua o tamanho mínimo das classes '
                         'ou o número de classes terminais.')
    # árvore podada: só ramos que levam a classes finais; nós com um único filho são colapsados
    keep = set()
    for i in final:
        j = i
        while j is not None:
            keep.add(j); j = nodes[j]['parent']

    def pruned(i):
        node = nodes[i]
        if i in final:
            return dict(leaf=i)
        kids = [pruned(c) for c in (node['children'] or []) if c in keep]
        if len(kids) == 1:
            return kids[0]
        return dict(order=node['order'], chi2=node.get('chi2'), children=kids)
    tree = pruned(0)
    leaf_order = []

    def walk(t):
        if 'leaf' in t:
            leaf_order.append(t['leaf'])
        else:
            for c in t['children']:
                walk(c)
    walk(tree)
    number = {leaf: k + 1 for k, leaf in enumerate(leaf_order)}

    def renumber(t):
        if 'leaf' in t:
            return dict(classe=number[t['leaf']])
        return dict(order=t['order'], chi2=t['chi2'], children=[renumber(c) for c in t['children']])
    tree = renumber(tree)
    # ---- perfis (χ² presença × classe) entre os ST classificados
    cls_of = np.zeros(n, dtype=np.int64)
    for leaf in final:
        cls_of[nodes[leaf]['members']] = number[leaf]
    classified = np.nonzero(cls_of > 0)[0]; Xc = X.rows(classified); cc = cls_of[classified]; nc = len(classified)
    tot = Xc.colsum()
    profiles = []; class_rows = []; per_class_chi = {}
    for k in range(1, len(final) + 1):
        sel = np.nonzero(cc == k)[0]; nk = len(sel); ink = Xc.rows(sel).colsum()
        chis = np.zeros(len(forms))
        for j in np.nonzero(tot > 0)[0]:
            a = ink[j]; b = nk - a; c = tot[j] - a; d = nc - nk - c
            chis[j] = chi2_2x2(a, b, c, d)
        per_class_chi[k] = (chis, ink)
        for j in np.argsort(-chis, kind='stable'):
            if abs(chis[j]) < 3.84:
                continue
            profiles.append(dict(Classe=k, Forma=forms[j], Chi2=round(float(chis[j]), 2), p=p_text(chi2_p(abs(chis[j]))),
                                 ST_na_classe=int(ink[j]), ST_total=int(tot[j]), Percentual=round(100 * ink[j] / tot[j], 1) if tot[j] else 0.0))
        class_rows.append(dict(Classe=k, ST=nk, Percentual=round(100 * nk / nc, 2)))
    if progress:
        progress(88)
    # ---- segmentos típicos
    seg_ids = [segs[active[i]]['Segmento'] for i in range(n)]
    typical = []
    for k in range(1, len(final) + 1):
        chis, _ = per_class_chi[k]; pos = np.where(chis > 0, chis, 0.0)
        sel = np.nonzero(cc == k)[0]; sub = Xc.rows(sel); score = sub.dot(pos)
        for rank, s in enumerate(np.argsort(-score, kind='stable')[:15], 1):
            gi = classified[sel[s]]; seg = segs[active[gi]]
            typical.append(dict(Classe=k, Ordem=rank, Pontuação=round(float(score[s]), 2), Segmento=seg['Segmento'], Texto=' '.join(seg['tokens'])))
    assign = [dict(Segmento=seg_ids[i], Classe=int(cls_of[i]) if cls_of[i] else 'não classificado') for i in range(n)]
    # ---- AFC das classes (formas mais associadas a cada classe)
    afc = ca_classes(per_class_chi, forms, len(final))
    if progress:
        progress(100)
    return dict(tree=tree, classes=class_rows, profiles=profiles, typical=typical, assignment=assign, afc=afc,
                stats=dict(segmentos=len(segs), segmentos_ativos=n, classificados=nc, nao_classificados=n - nc,
                           percentual_classificado=round(100 * nc / n, 2) if n else 0.0, formas_ativas=len(forms), tamanho_minimo=mincl),
                parameters=dict(size=size, classes=classes, min_freq=min_freq, max_forms=max_forms, min_class=min_class))


# ------------------------------------------------------------------- AFC
def ca(table):
    """Análise de correspondência de uma tabela densa (linhas × colunas)."""
    T = np.asarray(table, dtype=float); N = T.sum()
    if N <= 0 or min(T.shape) < 2:
        return None
    P = T / N; r = P.sum(1); c = P.sum(0)
    keep_r = r > 0; keep_c = c > 0
    P = P[keep_r][:, keep_c]; r = r[keep_r]; c = c[keep_c]
    S = (P - np.outer(r, c)) / np.sqrt(np.outer(r, c))
    U, s, Vt = np.linalg.svd(S, full_matrices=False)
    dims = max(0, min(P.shape) - 1); s = s[:dims]
    eig = s ** 2; total = eig.sum() or 1.0
    F = (U[:, :dims] * s) / np.sqrt(r)[:, None]; G = (Vt[:dims].T * s) / np.sqrt(c)[:, None]
    for d in range(dims):  # sinal determinístico
        if (G[:, d] ** 3).sum() < 0:
            F[:, d] = -F[:, d]; G[:, d] = -G[:, d]
    rows_full = np.zeros((len(keep_r), dims)); rows_full[keep_r] = F
    cols_full = np.zeros((len(keep_c), dims)); cols_full[keep_c] = G
    eig_safe = np.where(eig > 0, eig, 1.0)

    def ctr_cos(coords, mass, keep):
        # contribuição (%) de cada elemento à inércia do fator; cos² = qualidade da representação no fator
        ctr = np.zeros((len(keep), dims)); cos2 = np.zeros((len(keep), dims))
        if dims:
            sq = coords ** 2; ctr[keep] = 100 * mass[:, None] * sq / eig_safe
            dist = sq.sum(1, keepdims=True); cos2[keep] = np.divide(sq, dist, out=np.zeros_like(sq), where=dist > 0)
        return ctr, cos2
    rows_ctr, rows_cos2 = ctr_cos(F, r, keep_r); cols_ctr, cols_cos2 = ctr_cos(G, c, keep_c)
    return dict(rows=rows_full, cols=cols_full, inertia=[float(100 * e / total) for e in eig], eig=[float(e) for e in eig],
                rows_ctr=rows_ctr, rows_cos2=rows_cos2, cols_ctr=cols_ctr, cols_cos2=cols_cos2)


def quality(res, which, i, dims=3):
    """Colunas Ctr1… (contribuição, %) e Cos2_1… (qualidade) de um elemento da AFC."""
    ctr = res[f'{which}_ctr']; cos2 = res[f'{which}_cos2']; out = {}
    for d in range(min(dims, ctr.shape[1])):
        out[f'Ctr{d + 1}'] = round(float(ctr[i, d]), 2)
    for d in range(min(dims, cos2.shape[1])):
        out[f'Cos2_{d + 1}'] = round(float(cos2[i, d]), 3)
    return out


def ca_classes(per_class_chi, forms, k, per_class=30):
    sel = []
    for c in range(1, k + 1):
        chis, _ = per_class_chi[c]
        for j in np.argsort(-chis, kind='stable')[:per_class]:
            if chis[j] >= 3.84 and j not in sel:
                sel.append(int(j))
    if len(sel) < 2 or k < 2:
        return None
    table = np.array([[per_class_chi[c][1][j] for j in sel] for c in range(1, k + 1)])
    res = ca(table)
    if res is None:
        return None
    best = {j: max(range(1, k + 1), key=lambda c: per_class_chi[c][0][j]) for j in sel}
    pts = [dict(Elemento=forms[j], Tipo='forma', Classe=best[j], Chi2=round(float(per_class_chi[best[j]][0][j]), 2),
                p=p_text(chi2_p(abs(float(per_class_chi[best[j]][0][j])))),
                **{f'F{d + 1}': round(float(res['cols'][i, d]), 6) for d in range(min(3, res['cols'].shape[1]))}, **quality(res, 'cols', i))
           for i, j in enumerate(sel)]
    pts += [dict(Elemento=f'Classe {c}', Tipo='classe', Classe=c, Chi2=0.0, p='',
                 **{f'F{d + 1}': round(float(res['rows'][c - 1, d]), 6) for d in range(min(3, res['rows'].shape[1]))}, **quality(res, 'rows', c - 1))
            for c in range(1, k + 1)]
    return dict(points=pts, inertia=[round(x, 2) for x in res['inertia']])


def hyper_spec(N, K, n, k):
    """Especificidade de Lafon: +log10 p (sobre-representação) ou −log10 p (sub-representação), com sinal."""
    if N <= 0 or K <= 0 or n <= 0:
        return 0.0
    lg = math.lgamma

    def logpmf(x):
        return (lg(K + 1) - lg(x + 1) - lg(K - x + 1) + lg(N - K + 1) - lg(n - x + 1) - lg(N - K - n + x + 1)
                - lg(N + 1) + lg(n + 1) + lg(N - n + 1))
    lo, hi = max(0, n - (N - K)), min(n, K)
    mean = K * n / N
    if k >= mean:  # P(X >= k)
        x = k; lp = logpmf(x); total = 1.0; term = 1.0
        while x < hi:
            term *= (K - x) * (n - x) / ((x + 1) * (N - K - n + x + 1)); x += 1; total += term
            if term < 1e-12 * total:
                break
        logp = lp + math.log(total)
        return round(-logp / math.log(10), 4)
    x = k; lp = logpmf(x); total = 1.0; term = 1.0
    while x > lo:
        term *= x * (N - K - n + x) / ((K - x + 1) * (n - x + 1)); x -= 1; total += term
        if term < 1e-12 * total:
            break
    logp = lp + math.log(total)
    return round(logp / math.log(10), 4)


SPEC_MIN = 1.30103  # |especificidade| ≥ 1,30 ⇔ p ≤ 0,05


def spec_p(spec):
    """p de uma especificidade de Lafon (o índice é ±log10 p)."""
    return 10 ** (-abs(float(spec)))


def specificities(rows, terms, variable, min_freq=3, max_forms=150, progress=None, cancel=None):
    tset = set(terms); part_size = Counter(); counts = defaultdict(Counter); texts = Counter()
    for i, r in enumerate(rows):
        if i % 20 == 0:
            _chk(cancel)
        mod = str(r.get(variable, '') or '').strip() or '(sem valor)'
        tk = TOKEN_RE.findall(str(r.get('Texto', '')).lower())
        part_size[mod] += len(tk); texts[mod] += 1
        counts[mod].update(t for t in tk if t in tset)
    mods = sorted(part_size, key=lambda m: (-part_size[m], m))
    if len(mods) < 2:
        raise ValueError(f'A variável "{variable}" tem uma só modalidade: não há o que comparar.')
    N = sum(part_size.values()); total = Counter()
    for m in mods:
        total.update(counts[m])
    forms = [t for t in sorted(total, key=lambda t: (-total[t], t)) if total[t] >= min_freq]
    spec_rows = []; best = {}
    for i, t in enumerate(forms):
        if i % 200 == 0:
            _chk(cancel)
            if progress:
                progress(int(80 * i / max(1, len(forms))))
        row = dict(Forma=t, Frequência=total[t])
        for m in mods:
            row[m] = hyper_spec(N, total[t], part_size[m], counts[m][t])
        spec_rows.append(row); best[t] = max(abs(row[m]) for m in mods)
    plot_forms = sorted(forms, key=lambda t: (-best[t], t))[:max_forms]
    table = np.array([[counts[m][t] for m in mods] for t in plot_forms]) if plot_forms else np.zeros((0, len(mods)))
    afc = None
    if len(plot_forms) >= 2:
        res = ca(table)
        if res is not None:
            dims = min(3, res['rows'].shape[1])
            pts = []
            for i, t in enumerate(plot_forms):
                row = next(r for r in spec_rows if r['Forma'] == t)
                m = max(mods, key=lambda mm: row[mm])
                pts.append(dict(Elemento=t, Tipo='forma', Modalidade=m, Especificidade=row[m], p=p_text(spec_p(row[m])), Frequência=total[t],
                                **{f'F{d + 1}': round(float(res['rows'][i, d]), 6) for d in range(dims)}, **quality(res, 'rows', i)))
            pts += [dict(Elemento=m, Tipo='modalidade', Modalidade=m, Especificidade=0.0, p='', Frequência=part_size[m],
                         **{f'F{d + 1}': round(float(res['cols'][j, d]), 6) for d in range(dims)}, **quality(res, 'cols', j))
                    for j, m in enumerate(mods)]
            afc = dict(points=pts, inertia=[round(x, 2) for x in res['inertia']])
    if progress:
        progress(100)
    modalities = [dict(Modalidade=m, Textos=texts[m], Ocorrências=part_size[m], Formas_selecionadas=sum(counts[m].values())) for m in mods]
    # lista por modalidade (como as listas de especificidades do IRaMuTeQ): só associações com p ≤ 0,05
    by_mod = []
    for m in mods:
        lst = []
        for row in spec_rows:
            sp = row[m]
            if abs(sp) < SPEC_MIN:
                continue
            t = row['Forma']; k = counts[m][t]; exp = total[t] * part_size[m] / N
            lst.append(dict(Modalidade=m, Forma=t, Na_modalidade=k, Total=total[t], Esperado=round(exp, 2),
                            Percentual=round(100 * k / total[t], 1) if total[t] else 0.0, Especificidade=sp, p=p_text(spec_p(sp)),
                            Situação='sobrerrepresentada' if sp > 0 else 'sub-representada'))
        lst.sort(key=lambda r: (-r['Especificidade'], r['Forma']))
        by_mod += lst
    # contagens guardadas para testar depois grupos de palavras (ver group_specificities)
    counts_out = {t: [counts[m][t] for m in mods] for t in total}
    return dict(variable=variable, modalities=modalities, mods=mods, specificities=spec_rows, by_modality=by_mod, afc=afc,
                counts=counts_out, part_sizes=[part_size[m] for m in mods],
                parameters=dict(variable=variable, min_freq=min_freq, max_forms=max_forms))


def spec_table(result, form):
    """Uma palavra em todas as modalidades (significativa ou não), como a tabela de especificidades do IRaMuTeQ."""
    return _spec_rows(result, form, [form])


def group_specificities(result, name, words):
    """Grupo de palavras × modalidades: as palavras do grupo são somadas como se fossem uma forma só e testadas em cada
    modalidade com a mesma lei hipergeométrica das especificidades (índice de Lafon, ±log10 p)."""
    words = [w for w in dict.fromkeys(words) if w]
    found = [w for w in words if w in result.get('counts', {})]
    if not found:
        raise ValueError('Nenhuma das palavras do grupo aparece entre as formas desta análise.')
    return _spec_rows(result, name, found)


def _spec_rows(result, name, words):
    counts = result['counts']; sizes = result['part_sizes']; mods = result['mods']; N = sum(sizes)
    per = [sum(counts[w][j] for w in words if w in counts) for j in range(len(mods))]; K = sum(per); out = []
    for j, m in enumerate(mods):
        k = per[j]; sp = hyper_spec(N, K, sizes[j], k); exp = K * sizes[j] / N if N else 0.0
        out.append(dict(Grupo=name, Palavras=', '.join(words), Modalidade=m, Na_modalidade=k, Total=K, Esperado=round(exp, 2),
                        Percentual=round(100 * k / K, 1) if K else 0.0, Especificidade=sp, p=p_text(spec_p(sp)),
                        Situação=('sobrerrepresentado' if sp > 0 else 'sub-representado') if abs(sp) >= SPEC_MIN else 'sem diferença (p > 0,05)'))
    return out


# ------------------------------------------------------- núcleo de associação
def log_likelihood_2x2(a, b, c, d):
    """G² (log-verossimilhança, Dunning 1993) de uma tabela 2 × 2, com o sinal da associação (como o χ²)."""
    n = a + b + c + d
    if not n:
        return 0.0
    rows = (a + b, c + d); cols = (a + c, b + d); g = 0.0
    for o, r, k in ((a, 0, 0), (b, 0, 1), (c, 1, 0), (d, 1, 1)):
        e = rows[r] * cols[k] / n
        if o > 0 and e > 0:
            g += o * math.log(o / e)
    g *= 2
    return g if a * n >= (a + b) * (a + c) else -g


def core_association(rows, core, terms, size=40, min_cooc=2, progress=None, cancel=None):
    """Órbita lexical — núcleo de associação (análise própria do GraphoriText, não existe no IRaMuTeQ).

    O pesquisador escolhe uma palavra ou um grupo de palavras (o *núcleo*). Para a análise, o grupo funciona
    como uma unidade só: um segmento "tem o núcleo" quando contém qualquer uma das palavras do grupo; as
    palavras não são fundidas no texto. Para cada palavra de interesse, uma tabela 2 × 2 de segmentos
    (com/sem o núcleo × com/sem a palavra) dá a coocorrência, o χ² com sinal (atração/repulsão), o p, o p
    corrigido por Bonferroni (muitas palavras testadas) e medidas descritivas de força.
    """
    import analysis as AN
    core = [c for c in dict.fromkeys(core) if c]
    if not core:
        raise ValueError('Escolha ao menos uma palavra para o núcleo.')
    segs = AN.segment_corpus(rows, size, cancel=cancel)
    if progress:
        progress(30)
    coreset = set(core); cand = [t for t in dict.fromkeys(terms) if t not in coreset]
    candset = set(cand); N = len(segs)
    with_core = 0; seg_t = Counter(); both = Counter(); core_words = Counter()
    for i, s in enumerate(segs):
        if i % 2000 == 0:
            _chk(cancel)
        toks = set(s['tokens'])
        hit = toks & coreset
        if hit:
            with_core += 1; core_words.update(hit)
        present = toks & candset
        seg_t.update(present)
        if hit:
            both.update(present)
    if progress:
        progress(70)
    if not with_core:
        raise ValueError('Nenhum segmento contém as palavras do núcleo. Confira a grafia (ou se os compostos foram unidos).')
    tested = [t for t in cand if both[t] >= min_cooc]
    m = max(1, len(tested)); assoc = []
    for t in tested:
        a = both[t]; b = with_core - a; c = seg_t[t] - a; d = N - with_core - c
        chi = chi2_2x2(a, b, c, d); p = chi2_p(abs(chi))
        g2 = log_likelihood_2x2(a, b, c, d); pg = chi2_p(abs(g2))
        expected = seg_t[t] * with_core / N if N else 0.0
        # Delta P (direcional): quanto a presença do núcleo aumenta a chance de a forma aparecer
        dp = a / with_core - (c / (N - with_core) if N > with_core else 0.0)
        assoc.append(dict(Forma=t, Segmentos_com_a_forma=seg_t[t], Com_o_núcleo=a, Esperado=round(expected, 2),
                          Percentual_da_forma=round(100 * a / seg_t[t], 1) if seg_t[t] else 0.0,
                          Percentual_do_núcleo=round(100 * a / with_core, 1),
                          Razão=round(a / expected, 2) if expected else 0.0,
                          Jaccard=round(a / (a + b + c), 4) if (a + b + c) else 0.0,
                          Chi2=round(chi, 2), p=p_text(p), p_Bonferroni=p_text(min(1.0, p * m)),
                          G2=round(g2, 2), p_G2=p_text(pg), p_G2_Bonferroni=p_text(min(1.0, pg * m)),
                          MI=round(math.log2(a / expected), 3) if expected and a else 0.0, DeltaP=round(dp, 4),
                          Situação='atração' if chi > 0 else 'repulsão', _p=p, _pb=min(1.0, pg * m)))
    assoc.sort(key=lambda r: (-r['Chi2'], r['Forma']))
    composition = [dict(Palavra=w, Segmentos=core_words[w], Percentual_do_núcleo=round(100 * core_words[w] / with_core, 1)) for w in core]
    if progress:
        progress(100)
    return dict(core=core, composition=composition, associations=assoc,
                stats=dict(segmentos=N, segmentos_com_nucleo=with_core, percentual=round(100 * with_core / N, 2) if N else 0.0,
                           formas_testadas=len(tested), formas_candidatas=len(cand)),
                parameters=dict(core=core, size=size, min_cooc=min_cooc))
