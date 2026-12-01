"""Autoteste do executável: GraphoriText.exe --autoteste <pasta_de_saída>.

Executa um fluxo real sem interação e grava autoteste.json. Serve para validar o
pacote compilado (processos de cálculo, PDF, OCR, exportações) na máquina do usuário.
"""
import json
import sys
import time
import traceback
from pathlib import Path


def run(out):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    rep = dict(inicio=time.strftime('%Y-%m-%d %H:%M:%S'), etapas={}, frozen=bool(getattr(sys, 'frozen', False)))

    def step(name, fn):
        t = time.perf_counter()
        try:
            rep['etapas'][name] = dict(ok=True, resultado=fn(), s=round(time.perf_counter() - t, 2))
        except Exception as exc:
            rep['etapas'][name] = dict(ok=False, erro=f'{type(exc).__name__}: {exc}', trace=traceback.format_exc()[-1500:])
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QImage, QPainter, QColor, QFont
    app = QApplication.instance() or QApplication([])
    import app as A
    import ingest, engines
    from jobs import ProcessJob

    def make_inputs():
        import pymupdf
        doc = pymupdf.open(); p = doc.new_page(); p.insert_text((72, 72), 'Saúde da família e retorno ao trabalho com apoio.', fontsize=12)
        p2 = doc.new_page(); doc.save(out / 'P001.pdf'); doc.close()
        src = pymupdf.open(); sp = src.new_page(width=600, height=200); sp.insert_text((30, 110), 'retorno ao trabalho', fontsize=40)
        src[0].get_pixmap(dpi=150).save(str(out / 'ocr.png')); src.close()
        doc = pymupdf.open(); page = doc.new_page(width=600, height=200); page.insert_image(page.rect, filename=str(out / 'ocr.png')); doc.save(out / 'P002.pdf'); doc.close()
        (out / 'P003.txt').write_text('Saúde da família exige apoio. Retorno ao trabalho e saúde da família.', encoding='utf-8')
        return 'ok'
    step('criar_entradas', make_inputs)
    w = A.MainWindow(check_recovery=False); w.timer.stop(); w.recovery = out / 'recovery.graphoritext'
    state = {}

    def importar():
        it = ingest.interpret(sorted(out.glob('P00*')), 'documentos')
        w.apply_interpretation(it, files='autoteste'); state['it'] = it
        return {r['ID']: r['Extração'][:40] for r in it.rows}
    step('importar_pdf_txt_ocr', importar)

    def processo_separado():
        job = ProcessJob('preparation', 'scan_compounds', (w.project.data['rows'], 2, 5), {})
        got = {}
        job.signals.done.connect(lambda r: got.setdefault('r', r)); job.signals.error.connect(lambda e: got.setdefault('e', e))
        job.run(); app.processEvents()
        if 'e' in got:
            raise RuntimeError(got['e'])
        return got['r']['total_candidates']
    step('varredura_em_processo_separado', processo_separado)

    def preparar_e_analisar():
        p = w.project; page = w.compounds
        for t in ('saúde da família', 'retorno ao trabalho'):
            page.set_decision(t, 'Confirmado', 'Definido pelo pesquisador')
        from preparation import apply_compounds
        rows = [dict(r) for r in p.data['rows']]; res = apply_compounds(rows, ['saúde da família', 'retorno ao trabalho'])
        p.record_preparation(res['rows'], ['saúde da família', 'retorno ao trabalho'], res['method'], res['replacements'], p.row_hashes()); w.changed()
        p.summary()
        w.set_language('pt')
        from stopwords import stopword_set
        if len(stopword_set(p)) < 1000:
            raise RuntimeError('lista de stopwords padrão não foi carregada')
        import normalization as N
        res = N.detect(p.effective_rows(), dict(language='pt'))
        p.data['normalization'].update(suggestions=res, scan_fp=p.data['preparation']['revision'])
        if not p.ready_for_analysis():
            raise RuntimeError('ordem do método não liberou a análise: ' + ' '.join(p.analysis_blockers()))
        from page_analise import TermSelectionDialog
        d = TermSelectionDialog(w); an = w.execute_analysis(d.configuration())
        return [r['Palavra'] for r in an['rows'][:5]]
    step('preparar_e_frequencias', preparar_e_analisar)

    def exportar():
        ed = w.editor; ed.svg(str(out / 'grafico.svg')); ed.png(str(out / 'grafico.png'), width=1200); ed.pdf(str(out / 'grafico.pdf'))
        p = out / 'projeto.graphoritext'; w.project.save(p); q = A.Project.load(p)
        return dict(svg=(out / 'grafico.svg').stat().st_size, png=QImage(str(out / 'grafico.png')).width(), pdf=(out / 'grafico.pdf').stat().st_size,
                    reaberto=len(q.data['analyses']))
    step('exportar_e_reabrir', exportar)

    def modelos_de_grafico():
        import chart_styles as S
        from editor import render_elements
        an = w.project.data['analyses'][-1]; feitos = []
        for name in S.template_names('frequências'):
            els = S.build('frequências', an, S.style_from_template(name, 'frequências')); render_elements(els, 300); feitos.append(name)
        st = S.style_from_template('Nature', 'frequências'); w.editor.apply_style(dict(template='Nature', params=st), ask=False)
        w.editor.png(str(out / 'grafico_nature.png'), width=1200)
        return dict(modelos=len(feitos), aplicado=w.editor.chart['style']['template'])
    step('modelos_de_grafico', modelos_de_grafico)

    def analises_iramuteq():
        import random
        import lexical as L, chart_styles as S
        from editor import render_elements
        rnd = random.Random(3)
        temas = [['paciente', 'hospital', 'cuidado', 'enfermagem', 'tratamento', 'médico'], ['aluno', 'professor', 'escola', 'aula', 'ensino', 'turma'],
                 ['emprego', 'salário', 'empresa', 'chefe', 'contrato', 'carreira']]
        rows = [dict(ID=f'{i:03d}', grupo=f'g{i % 3}', Texto=' '.join(' '.join(rnd.sample(temas[i % 3], 5)) + '.' for _ in range(10))) for i in range(30)]
        terms = sorted({w for t in temas for w in t})
        chd = dict(method_key='chd', result=L.chd(rows, terms, size=10, classes=4, min_freq=2))
        esp = dict(method_key='especificidades', result=L.specificities(rows, terms, 'grupo', min_freq=2))
        est = dict(method_key='estatisticas', result=L.text_stats(rows))
        nuv = dict(method_key='nuvem', rows=[dict(Palavra=w, Frequência=10 + i, Textos=1) for i, w in enumerate(terms)], parameters=dict(top=50))
        for kind, an in (('dendrograma', chd), ('afc', chd), ('afc', esp), ('zipf', est), ('nuvem', nuv)):
            render_elements(S.build(kind, an, S.style_from_template('IRaMuTeQ clássico', kind)), 400)
        return dict(classes=len(chd['result']['classes']), classificados=chd['result']['stats']['percentual_classificado'])
    step('analises_iramuteq', analises_iramuteq)
    def botoes_em_portugues():
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import QCoreApplication
        from app import install_translations
        tr = install_translations(QApplication.instance())
        texto = QCoreApplication.translate('QPlatformTheme', 'Cancel')
        if tr.isEmpty() or texto == 'Cancel':
            raise RuntimeError('tradução pt-BR do Qt não carregada')
        return texto
    step('botoes_em_portugues', botoes_em_portugues)

    def planilha_ida_e_volta():
        import table_import as TI
        from core import export_table
        from pathlib import Path as _P
        f = out / 'ida_volta.xlsx'; export_table(str(f), ['ID', 'Texto'], [dict(ID='001', Texto='a' * 40000)], xlsx_policy='dividir')
        cols, rows = TI.read_table(f)
        assert cols == ['ID', 'Texto'] and len(rows[0]['Texto']) == 40000
        marca = _P(__file__).resolve().parent / 'assets' / 'marca_dagua.png'
        if not marca.exists():
            raise RuntimeError('marca d’água ausente')
        return dict(colunas=cols, marca=True)
    step('planilha_ida_e_volta', planilha_ida_e_volta)
    step('ocr_disponivel', ingest.ocr_available)
    w.dirty = False; w.close()
    rep['ok'] = all(e['ok'] for e in rep['etapas'].values())
    (out / 'autoteste.json').write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    return 0 if rep['ok'] else 1
