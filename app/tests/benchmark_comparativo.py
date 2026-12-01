"""Comparação 0.4 × 0.5 na mesma máquina (cada medida em processo próprio).

Uso: python tests/benchmark_comparativo.py PASTA_0_4 PASTA_0_5 [--scale 1] [--out arquivo.json]
O corpus é sintético (português, distribuição de Zipf, pontuação e compostos
recorrentes), com porte semelhante ao corpus de referência da 0.4
(≈9,5 MB/77 textos; --scale 10 ≈ 95 MB/770 textos). Não substitui o teste com
o corpus real do pesquisador.
"""
import argparse
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

FUNC = 'de a o que e do da em um para é com não uma os no se na por mais as dos como mas ao ele das à seu sua ou quando muito nos já eu também só pelo pela até isso ela entre depois sem mesmo aos seus quem nas me esse eles você essa num nem suas meu às minha numa pelos elas qual nós lhe deles essas esses pelas este dele tu te vocês vos lhes meus minhas teu tua teus tuas nosso nossa nossos nossas dela delas esta estes estas aquele aquela aqueles aquelas isto aquilo'.split()
COMPOUNDS = ['saúde da família', 'retorno ao trabalho', 'atenção básica', 'políticas públicas', 'rede de apoio', 'saúde mental', 'cuidado em saúde', 'qualidade de vida']


def make_corpus(path, texts=77, target_bytes=9_500_000, seed=11):
    rnd = random.Random(seed)
    syll = ['ba', 'ca', 'da', 'fa', 'ga', 'la', 'ma', 'na', 'pa', 'ra', 'sa', 'ta', 'va', 'be', 'ce', 'de', 'le', 'me', 'ne', 'pe', 're', 'se', 'te',
            'bi', 'ci', 'di', 'li', 'mi', 'ni', 'pi', 'ri', 'si', 'ti', 'bo', 'co', 'do', 'lo', 'mo', 'no', 'po', 'ro', 'so', 'to', 'ção', 'ões', 'ão', 'ês', 'ú', 'á']
    lex = sorted({''.join(rnd.choice(syll) for _ in range(rnd.randint(2, 4))) for _ in range(60000)})
    import itertools
    cum = list(itertools.accumulate(1 / (i + 1) ** 1.05 for i in range(len(lex))))
    per_text = target_bytes // texts
    out = []
    for t in range(texts):
        words = []; size = 0
        while size < per_text:
            n = rnd.randint(8, 25); sent = []
            for _ in range(n):
                r = rnd.random()
                w = rnd.choice(FUNC) if r < 0.42 else rnd.choice(COMPOUNDS) if r < 0.45 else rnd.choices(lex, cum_weights=cum)[0]
                sent.append(w)
            s = ' '.join(sent).capitalize() + rnd.choice(['.', '.', '.', '?', '!', ';', ','])
            words.append(s); size += len(s.encode('utf-8')) + 1
        out.append(f'**** *id_{t + 1:03d} *grupo_{"ab"[t % 2]}\n' + ' '.join(words) + '\n')
    Path(path).write_text(''.join(out), encoding='utf-8')


WORKER = r'''
import sys, time, json, copy, os
code, corpus, task, tmp = sys.argv[1:5]
sys.path.insert(0, code)
import psutil
proc = psutil.Process()
def peak(): return round(proc.memory_info().peak_wset / 2**20, 1)
base = peak()
from core import import_corpus
t = time.perf_counter(); cols, rows = import_corpus(corpus); res = {'import_s': round(time.perf_counter() - t, 3)}
res['mem_after_import_mb'] = peak()
if task == 'lexical':
    from core import lexical_summary
    t = time.perf_counter(); s = lexical_summary(rows); res['lexical_s'] = round(time.perf_counter() - t, 3); res['forms'] = len(s['entries'])
elif task == 'scan':
    from preparation import scan_compounds
    t = time.perf_counter(); r = scan_compounds(rows, 3); res['scan_s'] = round(time.perf_counter() - t, 3)
    res['candidates_total'] = r['total_candidates']; res['candidates_listed'] = len(r['candidates'])
elif task == 'apply':
    from preparation import apply_compounds
    t = time.perf_counter(); apply_compounds(rows, ['saúde da família', 'retorno ao trabalho', 'atenção básica', 'políticas públicas']); res['apply_s'] = round(time.perf_counter() - t, 3)
elif task == 'persist':
    from core import Project
    from preparation import apply_compounds
    p = Project(); p.data.update(columns=cols, rows=rows)
    new = hasattr(p, 'record_preparation')
    terms = ['saúde da família', 'retorno ao trabalho']
    if new:
        p.ensure_uids(); p.set_source('bench')
        a = apply_compounds(p.data['rows'], terms); p.record_preparation(a['rows'], terms, a['method'], a['replacements'], p.row_hashes())
    else:
        a = apply_compounds(rows, terms); a.update(terms=terms, created='x'); p.data['prepared'] = a
    eff = p.effective_rows()
    for i in range(5):  # cinco análises sobre o mesmo corpus
        if new:
            rid = p.add_revision('entrada de análise', 'bench', eff); p.data['analyses'].append({'id': f'A{i}', 'revision': rid})
        else:
            p.data['analyses'].append({'id': f'A{i}', 'corpus_snapshot': copy.deepcopy(eff)})
    t = time.perf_counter()
    snap = p.to_disk() if new else copy.deepcopy(p.data)
    res['autosave_snapshot_gui_s'] = round(time.perf_counter() - t, 3)
    path = os.path.join(tmp, 'p.graphoritext')
    t = time.perf_counter(); p.save(path); res['save_s'] = round(time.perf_counter() - t, 3)
    res['file_mb'] = round(os.path.getsize(path) / 2**20, 1)
    t = time.perf_counter(); Project.load(path); res['open_s'] = round(time.perf_counter() - t, 3)
res['peak_mb'] = peak(); res['peak_task_mb'] = round(res['peak_mb'] - res['mem_after_import_mb'], 1)
print(json.dumps(res))
'''


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('old'); ap.add_argument('new'); ap.add_argument('--scale', type=int, default=1)
    ap.add_argument('--out', default='benchmark_comparativo.json'); args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        corpus = Path(tmp) / 'corpus.txt'
        make_corpus(corpus, 77 * args.scale, 9_500_000 * args.scale)
        worker = Path(tmp) / 'worker.py'; worker.write_text(WORKER, encoding='utf-8')
        result = dict(corpus_bytes=corpus.stat().st_size, texts=77 * args.scale, results={})
        for task in ('lexical', 'scan', 'apply', 'persist'):
            for label, code in (('0.4', args.old), ('0.5', args.new)):
                out = subprocess.run([sys.executable, str(worker), str(Path(code).resolve()), str(corpus), task, tmp], capture_output=True, text=True)
                if out.returncode:
                    result['results'][f'{task}/{label}'] = {'erro': out.stderr[-400:]}
                else:
                    result['results'][f'{task}/{label}'] = json.loads(out.stdout.strip().splitlines()[-1])
                print(task, label, result['results'][f'{task}/{label}'], flush=True)
        Path(args.out).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
