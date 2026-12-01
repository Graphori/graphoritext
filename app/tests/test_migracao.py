"""Testes das funções de entrada, normalização, fichas e IRaMuTeQ e das melhorias da 0.5 (sem interface)."""
import csv
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import helpers  # noqa: F401  (ajusta sys.path)
import analysis as A
import fichas
import graphics as G
import ingest
import iramuteq
import normalization as N
import notebooklm
from core import Project, export_table, import_corpus, read_text_file, UID
from preparation import apply_compounds, scan_compounds, contexts, existing_compounds


def make_docx(path, paragraphs):
    body = ''.join(f'<w:p><w:r><w:t xml:space="preserve">{p}</w:t></w:r></w:p>' for p in paragraphs)
    xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f'<w:body>{body}</w:body></w:document>')
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('[Content_Types].xml', '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr('word/document.xml', xml)


def make_pdf(path, pages):
    import fitz
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text, fontsize=11)
    doc.save(path); doc.close()


class IngestTests(unittest.TestCase):
    def test_documents_docx_txt_pdf_encodings_and_ids(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            make_docx(d / 'P001_entrevista.docx', ['Saúde da família é central.', 'Retorno ao trabalho.'])
            (d / 'ENT002.txt').write_bytes('Ação e coração em cp1252'.encode('cp1252'))
            (d / 'ent003.txt').write_text('Texto UTF-16 com acentuação', encoding='utf-16')
            make_pdf(d / 'LIV-004.pdf', ['Primeira página nativa com texto suficiente para extração.', 'Segunda página.'])
            (d / 'quebrado.docx').write_text('não é zip')
            it = ingest.interpret(sorted(d.iterdir()), 'documentos')
            ids = [r['ID'] for r in it.rows]
            self.assertIn('P001', ids); self.assertIn('ENT002', ids); self.assertIn('ENT003', ids); self.assertIn('LIV-004', ids)
            byid = {r['ID']: r for r in it.rows}
            self.assertEqual(byid['ENT002']['Texto'], 'Ação e coração em cp1252'); self.assertIn('cp1252', byid['ENT002']['Extração'])
            self.assertIn('acentuação', byid['ENT003']['Texto'])
            self.assertIn('Saúde da família', byid['P001']['Texto'])
            self.assertIn('Primeira página', byid['LIV-004']['Texto']); self.assertTrue(byid['LIV-004']['Extração'].startswith('pdf_'))
            self.assertEqual(len(it.failures), 1); self.assertIn('quebrado.docx', it.failures[0])

    def test_pdf_page_level_ocr_decision(self):
        # Página sem texto não derruba a extração das demais (origem só fazia OCR do PDF inteiro).
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'misto.pdf'; make_pdf(p, ['Página com texto nativo suficiente aqui.', ''])
            text, method, detail = ingest.pdf_text(p, ocr='nunca')
            self.assertIn('nativo', text); self.assertIn('p1:nativo', detail); self.assertIn('p2:vazia', detail)
            self.assertEqual(method, 'texto_nativo_paginas_sem_texto_revisar')

    def test_consolidated_headers_and_errors(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'cons.txt'
            p.write_text('**** *id_001 *grupo_a\nTexto um.\n**** *id_ART_078 *grupo_b\nTexto dois.\n', encoding='utf-8')
            it = ingest.interpret([p], 'consolidado')
            self.assertEqual([r['ID'] for r in it.rows], ['001', 'ART_078']); self.assertEqual(it.rows[1]['grupo'], 'b')
            p.write_text('instrução externa\n**** *id_001\nx', encoding='utf-8')
            it = ingest.interpret([p], 'consolidado'); self.assertTrue(it.failures)
            p.write_text('**** *id_001\nx\n**** *id_001\ny', encoding='utf-8')
            it = ingest.interpret([p], 'consolidado'); self.assertTrue(any('duplicados' in i for i in it.issues))

    def test_table_choice_of_columns_and_sheet(self):
        from openpyxl import Workbook
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 't.xlsx'; wb = Workbook(); ws = wb.active; ws.title = 'capa'; ws.append(['x']); ws2 = wb.create_sheet('dados')
            ws2.append(['codigo', 'resposta', 'grupo']); ws2.append(['007', 'Resposta longa sobre saúde da família', 'A']); ws2.append(['A-12', 'Outra resposta', 'B'])
            for row in ws2.iter_rows(min_row=2, max_col=1):
                row[0].data_type = 's'
            wb.save(p)
            self.assertEqual(ingest.sheet_names(p), ['capa', 'dados'])
            a = ingest.analyze_sheet(p, 'dados'); self.assertEqual(a['text_column'], 'resposta'); self.assertEqual(a['id_column'], 'codigo')
            it = ingest.interpret([p], 'tabela', dict(sheet='dados', text_column='resposta', id_column='codigo'))
            self.assertEqual([r['ID'] for r in it.rows], ['007', 'A-12']); self.assertEqual(it.columns, ['ID', 'Texto', 'grupo'])

    def test_prepared_hint_and_detection(self):
        rows = [dict(ID='1', Texto='A saúde_da_família e o retorno_ao_trabalho. saúde_da_família')]
        top, total = existing_compounds(rows)
        self.assertEqual(total, 3); self.assertEqual(top[0], ('saúde_da_família', 2))
        self.assertIn('sublinhado', ingest.prepared_hint(rows))


class CompoundTests(unittest.TestCase):
    def test_connectives_rare_overlap_already_joined_idempotent(self):
        rows = [dict(ID='A', Texto='Saúde da família, saúde da família ampliada e SAÚDE DA FAMÍLIA. Termo raríssimo aqui. já saúde_da_família unida.')]
        terms = ['saúde da família', 'saúde da família ampliada', 'termo raríssimo']
        once = apply_compounds(rows, terms)
        self.assertEqual(once['rows'][0]['Texto'], 'saúde_da_família, saúde_da_família_ampliada e saúde_da_família. termo_raríssimo aqui. já saúde_da_família unida.')
        twice = apply_compounds(once['rows'], terms)
        self.assertEqual(twice['rows'][0]['Texto'], once['rows'][0]['Texto'])  # repetível
        rep = {r['Termo']: r for r in once['replacements']}
        self.assertEqual(rep['termo raríssimo']['Ocorrências'], 1)  # termo manual raro varrido no texto integral
        self.assertIn('da', rows[0]['Texto'].split())  # original preservado

    def test_scan_not_starting_or_ending_with_functional_and_pmi(self):
        rows = [dict(ID=str(i), Texto='retorno ao trabalho e saúde da família. ' * 3) for i in range(3)]
        res = scan_compounds(rows, 3)
        terms = {r['Termo']: r for r in res['candidates']}
        self.assertIn('retorno ao trabalho', terms); self.assertIn('saúde da família', terms)
        self.assertNotIn('ao trabalho', terms); self.assertNotIn('retorno ao', terms)
        self.assertIsNotNone(terms['saúde da']['PMI'] if 'saúde da' in terms else 1)
        self.assertEqual(terms['retorno ao trabalho']['Textos'], 3)

    def test_contexts_full_text(self):
        rows = [dict(ID='1', Texto='x ' * 50000 + 'Saúde   da\nfamília fim'), dict(ID='2', Texto='saúde_da_família não conta')]
        res = contexts(rows, 'saúde da família')
        self.assertEqual(res['total'], 1); self.assertEqual(res['hits'][0]['ID'], '1')

    def test_cancel(self):
        from core import Cancelled
        rows = [dict(ID=str(i), Texto='a b c d ' * 100) for i in range(100)]
        with self.assertRaises(Cancelled):
            scan_compounds(rows, cancel=lambda: True)


class NormalizationTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(ID='1', Texto='A saúde pública e a saúde. A saude falha. casa casas caso casos casa caso. ' * 2 + 'Red pill, redpill, red-pill.'),
                     dict(ID='2', Texto='saúde saúde saúde casa caso red pill red pill')]

    def test_accents_preserved_and_accent_variant_category(self):
        sug = N.detect(self.rows)
        acc = [s for s in sug if s['Categoria'] == 'Variante de acentuação']
        self.assertTrue(any(s['Forma'] == 'saude' and s['Destino sugerido'] == 'saúde' for s in acc))
        for s in sug:
            s['Decisão'] = 'Aplicar' if s['Forma'] in ('saude', 'redpill', 'red-pill', 'red pill') else 'Pendente'
        rules, errors = N.validate_rules(sug); self.assertFalse(errors)
        out = N.apply_rules(self.rows, rules)['rows'][0]['Texto']
        self.assertIn('A saúde pública', out)  # acento e maiúscula de "A" preservados fora das regras
        self.assertNotIn('saude ', out); self.assertIn('red_pill, red_pill, red_pill.', out)

    def test_gender_not_chained(self):
        sug = N.detect(self.rows)
        number = {s['Forma']: s['Destino sugerido'] for s in sug if s['Categoria'] == 'Variante de número'}
        self.assertEqual(number.get('casas'), 'casa'); self.assertEqual(number.get('casos'), 'caso')
        self.assertNotEqual(number.get('casos'), 'casa')

    def test_rule_validation_chain_and_conflict(self):
        s = [dict(N.make('X', 'aa', 'bb', 1, 1, ''), Decisão='Aplicar'), dict(N.make('X', 'bb', 'cc', 1, 1, ''), Decisão='Aplicar'),
             dict(N.make('Y', 'dd', 'ee ff', 1, 1, ''), Decisão='Aplicar')]
        rules, errors = N.validate_rules(s)
        self.assertTrue(any('Cadeia' in e for e in errors))
        self.assertEqual([r['Destino'] for r in rules if r['Forma'] == 'dd'], ['ee_ff'])

    def test_stable_ids_and_notebooklm_roundtrip(self):
        sug = N.detect(self.rows)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / 's.txt'; notebooklm.export_suggestions(out, sug, self.rows)
            text = out.read_text(encoding='utf-8'); self.assertIn('PRIVACIDADE', text); self.assertIn(sug[0]['ID'], text)
            ret = Path(d) / 'r.txt'
            ret.write_text(f"[SUGESTAO]\nID_SUGESTAO: {sug[0]['ID']}\nMANTER: NAO\nMOTIVO_TRIAGEM: espúrio\n[/SUGESTAO]\n"
                           f"[SUGESTAO]\nID_SUGESTAO: {sug[1]['ID']}\nMANTER: SIM\nDESTINO_RECOMENDADO: x\n[/SUGESTAO]", encoding='utf-8')
            res = notebooklm.import_filter(ret, sug)
            self.assertEqual((res['keep'], res['discard']), (1, 1)); self.assertTrue(sug[0]['Triagem externa'].startswith('Descartar'))
            self.assertEqual(sug[0]['Decisão'], 'Pendente')  # decisão continua do pesquisador
            again = N.merge_previous(N.detect(self.rows), sug)  # IDs estáveis entre detecções
            self.assertEqual(again[0]['Triagem externa'], sug[0]['Triagem externa'])
            ret.write_text(f"[SUGESTAO]\nID_SUGESTAO: {sug[0]['ID']}\nORIGINAL: outra coisa\n[/SUGESTAO]", encoding='utf-8')
            with self.assertRaises(ValueError):
                notebooklm.import_filter(ret, sug)
            ret.write_text("[SUGESTAO]\nID_SUGESTAO: S000001\n[/SUGESTAO]", encoding='utf-8')
            with self.assertRaises(ValueError):
                notebooklm.import_filter(ret, sug)


class IramuteqTests(unittest.TestCase):
    def test_header_variable_names_ids_and_blocking(self):
        rows = [dict(ID='LIV-004', Texto='texto um', **{'faixa etária': '18 a 25', 'Sexo': 'Feminino', 'obs': 'sem_info'}),
                dict(ID='ART_078', Texto='texto dois', **{'faixa etária': '', 'Sexo': 'Masculino', 'obs': 'x'})]
        cols = ['ID', 'Texto', 'faixa etária', 'Sexo', 'obs']
        h = iramuteq.header(rows[0], ['faixa etária', 'Sexo', 'obs'])
        self.assertEqual(h, '**** *id_liv004 *faixaetaria_18_a_25 *sexo_feminino')
        self.assertFalse(iramuteq.blocking(iramuteq.check(rows, cols)))
        bad = rows + [dict(ID='LIV004', Texto='colide\n**** linha', **{'faixa etária': '', 'Sexo': '', 'obs': ''})]
        items = {i['Item'] for i in iramuteq.blocking(iramuteq.check(bad, cols))}
        self.assertIn('Colisão de IDs após adaptação', items); self.assertIn('Linha iniciada por ****', items)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                iramuteq.export(Path(d) / 'c.txt', bad, cols, ['Sexo'])
            path, mapping = iramuteq.export(Path(d) / 'c.txt', rows, cols, ['Sexo'])
            back_cols, back = import_corpus(path)
            self.assertEqual([r['ID'] for r in back], ['liv004', 'art078']); self.assertEqual(back[0]['sexo'], 'feminino')
            self.assertEqual(mapping[0]['ID original'], 'LIV-004')


class FichasTests(unittest.TestCase):
    def test_fichas_join_and_xlsx_conversion(self):
        from fichas_xlsx import converter_txts_xlsx
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            f1 = d / 'Registro_001.txt'
            f1.write_text('=== INÍCIO DO REGISTRO ===\n[IDENTIFICAÇÃO]\nTIPO_DOCUMENTO: Artigo\nTITULO: Um estudo\nIDIOMA: Português\n'
                          '[DADOS BIBLIOGRÁFICOS]\nANO: 2024\n[REFERÊNCIAS]\nREFERENCIA_001\nAUTORES: Silva\nANO: 2020\n=== FIM DO REGISTRO ===', encoding='utf-8')
            fs = fichas.importar_fichas_notebook([f1])
            self.assertEqual(fs[0].id_documento, '001'); self.assertEqual(fs[0].campos['ANO_PUBLICACAO'], '2024')
            rows = [dict(ID='001', Texto='t', ano_publicacao='1999'), dict(ID='002', Texto='u')]
            cols, out, rep = fichas.join_fichas(rows, ['ID', 'Texto', 'ano_publicacao'], fs, ['ANO_PUBLICACAO', 'IDIOMA'])
            self.assertEqual(out[0]['ano_publicacao'], '1999'); self.assertTrue(rep['conflitos'])  # não sobrescreve sem pedir
            self.assertEqual(out[0]['idioma'], 'Português'); self.assertEqual(rep['sem_ficha'], ['002'])
            res = converter_txts_xlsx([f1], d / 'b.xlsx')
            self.assertEqual(res['registros'], 1); self.assertEqual(res['referencias'], 1)
            from openpyxl import load_workbook
            wb = load_workbook(d / 'b.xlsx'); self.assertIn('Base_unificada', wb.sheetnames); wb.close()


class ProjectTests(unittest.TestCase):
    def test_revisions_shared_staleness_selective_and_roundtrip(self):
        p = Project(); p.data['columns'] = ['ID', 'Texto', 'G']
        p.data['rows'] = [dict(ID='001', Texto='Saúde da família e trabalho. ' * 5, G='a'), dict(ID='LIV-004', Texto='Linha1\nLinha2 saúde da família', G='b')]
        p.ensure_uids(); p.set_source('teste')
        helpers.prepare(p, ['saúde da família'])
        self.assertEqual(p.preparation_state()[0], 'válida')
        r1 = p.add_revision('entrada de análise', 'x', p.effective_rows()); r2 = p.add_revision('entrada de análise', 'y', p.effective_rows())
        self.assertEqual(r1, r2)  # revisão compartilhada, sem cópia duplicada
        p.data['rows'][0]['G'] = 'z'; p.touch(False)
        self.assertEqual(p.preparation_state()[0], 'válida'); self.assertEqual(p.effective_rows()[0]['G'], 'z')
        self.assertIn('saúde_da_família', p.effective_rows()[0]['Texto'])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'p.graphoritext'; p.save(path)
            raw = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(raw['schema'], 2); self.assertTrue(raw['blobs'])
            q = Project.load(path)
            self.assertEqual(q.effective_rows(), p.effective_rows()); self.assertEqual(q.data['revisions'].keys(), p.data['revisions'].keys())
        p.data['rows'][1]['Texto'] += ' mudou'; p.touch(True)
        st, det = p.preparation_state(); self.assertEqual(st, 'desatualizada'); self.assertIn('1 texto(s) alterado(s)', det)
        self.assertFalse(p.ready_for_analysis())

    def test_schema1_migration_from_040_example(self):
        example = Path(__file__).resolve().parents[1] / 'examples' / 'exemplo.graphoritext'
        if not example.exists():
            self.skipTest('exemplo 0.4 ausente')
        raw = json.loads(example.read_text(encoding='utf-8'))
        q = Project.load(example)
        self.assertEqual(q.data['schema'], 2); self.assertEqual([r['ID'] for r in q.data['rows']], [r['ID'] for r in raw['rows']])
        self.assertTrue(q.data['migrations']); self.assertTrue(all(r.get(UID) for r in q.data['rows']))
        self.assertEqual(len(q.data['analyses']), len(raw.get('analyses', [])))
        for a in q.data['analyses']:
            self.assertNotIn('corpus_snapshot', a)

    def test_xlsx_limit_never_silent_and_formula_literal(self):
        rows = [dict(ID='001', Texto='á' * 40000 + 'fim', G='=1+1')]
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                export_table(Path(d) / 'a.xlsx', ['ID', 'Texto', 'G'], rows)
            export_table(Path(d) / 'b.xlsx', ['ID', 'Texto', 'G'], rows, xlsx_policy='dividir')
            from openpyxl import load_workbook
            wb = load_workbook(Path(d) / 'b.xlsx'); ws = wb['Tabela']
            header = [c.value for c in ws[1]]; vals = [c.value for c in ws[2]]
            self.assertEqual(header, ['ID', 'Texto', 'Texto (parte 2)', 'G'])
            self.assertEqual(vals[1] + vals[2], rows[0]['Texto']); self.assertEqual(vals[3], '=1+1'); self.assertEqual(ws['D2'].data_type, 's')
            self.assertIn('Leia-me', wb.sheetnames); wb.close()
            for suf in ('csv', 'txt'):
                export_table(Path(d) / f'c.{suf}', ['ID', 'Texto', 'G'], rows)
                self.assertEqual(import_corpus(Path(d) / f'c.{suf}')[1], rows)

    def test_large_xlsx_fast_progress_and_cancel_leaves_no_file(self):
        # Regressão: a 0.5.0 inicial levava 409 s para 61.887 linhas (max_row a cada linha).
        import time
        from core import Cancelled
        rows = [dict(Palavra=f'forma{i}', Frequência=i, Textos=i % 77) for i in range(60000)]
        seen = []
        with tempfile.TemporaryDirectory() as d:
            t = time.perf_counter()
            export_table(Path(d) / 'v.xlsx', ['Palavra', 'Frequência', 'Textos'], rows, progress=seen.append)
            self.assertLess(time.perf_counter() - t, 30)
            self.assertEqual(seen[-1], 100); self.assertGreater(len(seen), 10)
            with self.assertRaises(Cancelled):
                export_table(Path(d) / 'c.xlsx', ['Palavra'], rows, cancel=lambda: True)
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ['v.xlsx'])  # nada parcial

    def test_complex_ids_accents_linebreaks_roundtrip(self):
        rows = [dict(ID=i, Texto=t) for i, t in [('007', 'ação\nlinha 2;"aspas"\tTAB'), ('LIV-004', 'çãõ ü'), ('ART_078', '=SOMA(A1)'), ('x y', 'texto')]]
        with tempfile.TemporaryDirectory() as d:
            for suf in ('csv', 'txt', 'xlsx'):
                export_table(Path(d) / f'a.{suf}', ['ID', 'Texto'], rows)
                self.assertEqual(import_corpus(Path(d) / f'a.{suf}')[1], rows, suf)


class AnalysisTests(unittest.TestCase):
    def test_mst_against_bruteforce(self):
        import itertools
        import random
        rnd = random.Random(3)
        nodes = list('abcdef')
        edges = [(a, b, rnd.randint(1, 9)) for a, b in itertools.combinations(nodes, 2)]
        tree = A.maximum_spanning_tree(nodes, edges)
        self.assertEqual(len(tree), len(nodes) - 1)
        best = 0
        for combo in itertools.combinations(edges, len(nodes) - 1):
            parent = {n: n for n in nodes}

            def f(x):
                while parent[x] != x:
                    x = parent[x]
                return x
            ok = True
            for a, b, w in combo:
                ra, rb = f(a), f(b)
                if ra == rb:
                    ok = False; break
                parent[ra] = rb
            if ok:
                best = max(best, sum(w for _, _, w in combo))
        self.assertEqual(sum(w for _, _, w in tree), best)

    def test_similitude_known_example_and_segments_traceable(self):
        rows = [dict(ID='T1', Texto='saúde família. saúde família. saúde apoio.'), dict(ID='T2', Texto='trabalho apoio.')]
        r = A.similitude(rows, ['saúde', 'família', 'apoio', 'trabalho'], size=2)
        self.assertEqual({n['Termo']: n['Segmentos'] for n in r['nodes']}, {'saúde': 3, 'família': 2, 'apoio': 2, 'trabalho': 1})
        e = {(x['Termo_A'], x['Termo_B']): x['Coocorrência'] for x in r['edges']}
        self.assertEqual(e, {('família', 'saúde'): 2, ('apoio', 'saúde'): 1, ('apoio', 'trabalho'): 1})
        self.assertEqual([s['Segmento'] for s in r['segment_table']], ['T1#s001', 'T1#s002', 'T1#s003', 'T2#s001'])
        j = A.similitude(rows, ['saúde', 'família', 'apoio', 'trabalho'], size=2, index='jaccard')
        ej = {(x['Termo_A'], x['Termo_B']): x['Índice'] for x in j['edges']}
        self.assertAlmostEqual(ej[('família', 'saúde')], 2 / 3, places=5)

    def test_segmentation_sizes(self):
        segs = A.segment_text('Uma frase. ' * 30 + ('palavra ' * 200) + '.', 40)
        self.assertTrue(all(len(s) <= 80 for s in segs)); self.assertEqual(sum(map(len, segs)), 60 + 200)


class GraphicsTests(unittest.TestCase):
    def test_svg_roundtrip_real_objects(self):
        els = [G.element('rect', 'Barra', geometry=[0, 0, 630, 26], x=245, y=100, fill='#168a9b', color='#168a9b'),
               G.element('line', 'Eixo', geometry=[240, 620, 920, 620], width=2),
               G.element('text', 'Rótulo', text='saúde', x=230, y=113, anchor='end', vcenter=True),
               G.element('text', 'Título', text='Título', x=65, y=25, font=24, bold=True)]
        svg = G.to_svg(els, dict(teste=True), (0, 0, 1000, 700))
        back, rep = G.from_svg(svg)
        self.assertEqual(rep['recovered'], {'rect': 1, 'line': 1, 'text': 2})
        bar = next(e for e in back if e['type'] == 'rect')
        self.assertAlmostEqual(bar['x'], 245, places=1); self.assertAlmostEqual(bar['geometry'][2], 630, places=1)
        lab = next(e for e in back if e['type'] == 'text' and e['text'] == 'saúde')
        self.assertEqual((lab['anchor'], lab['vcenter']), ('end', True)); self.assertAlmostEqual(lab['y'], 113, places=1)

    def test_style_templates_build_every_chart(self):
        import chart_styles as S
        rows = [dict(Palavra=w, Frequência=n, Textos=1) for w, n in [('saúde', 9), ('família', 7), ('saúde_da_família', 4), ('cuidado', 2)]]
        nodes = [dict(Termo=t, Segmentos=n) for t, n in [('a', 9), ('b', 5), ('c', 4), ('d', 3), ('e', 2)]]
        edges = [dict(Termo_A=a, Termo_B=b, Coocorrência=w, Índice=w, Grafo='árvore máxima') for a, b, w in
                 [('a', 'b', 4), ('a', 'c', 3), ('c', 'd', 2), ('d', 'e', 1)]]
        sim = dict(result=dict(nodes=nodes, edges=edges, parameters=dict(size=40, index='coocorrência', graph='árvore máxima')),
                   layout={t: [i * 50, (i % 2) * 40] for i, t in enumerate('abcde')})
        freq = dict(rows=rows, parameters=dict(top=10))
        for kind, an in (('frequências', freq), ('similitude', sim)):
            for name in S.template_names(kind):
                els = S.build(kind, an, S.style_from_template(name, kind))
                refs = {e['data_ref'] for e in els if e['role'] in ('bar', 'node', 'label')}
                expected = {r['Palavra'] for r in rows} if kind == 'frequências' else set('abcde')
                self.assertTrue(expected <= refs, (kind, name))  # todos os dados aparecem em todos os modelos
                self.assertTrue(G.to_svg(els, {}, (0, 0, 1000, 700)).startswith('<svg'))
        for form in ('Barras horizontais', 'Colunas verticais', 'Pirulito (lollipop)', 'Pontos (dot plot)'):
            st = S.style_from_template('GraphoriText (padrão)', 'frequências'); st.update(freq_form=form, underscore=True)
            els = S.build('frequências', freq, st)
            self.assertTrue(any(e.get('text') == 'saúde da família' for e in els), form)

    def test_pending_items_can_be_marked_resolved(self):
        from core import Project
        p = Project(); p.data['rows'] = [dict(ID='1', Texto='um texto')]; p.ensure_uids()
        todos = p.pending_all(); self.assertTrue(todos); item = todos[0]
        p.set_pending_resolved(item, True); self.assertNotIn(item, p.pending_items()); self.assertIn(item, p.pending_all())
        p.set_pending_resolved(item, False); self.assertIn(item, p.pending_items())

    def test_old_version_names_still_work(self):
        """Projetos, modelos, paletas e temas gravados pelas versões até 0.9.0 continuam valendo."""
        import chart_styles as S, theme, json, tempfile
        from core import Project, LEGACY
        self.assertEqual(S.template_name(f'{LEGACY} (padrão)'), 'GraphoriText (padrão)')
        self.assertEqual(S.style_from_template(f'{LEGACY} (padrão)', 'frequências')['palette'], 'Marca GraphoriText')
        self.assertEqual(S.complete({'palette': f'Marca {LEGACY}', 'colors': None})['colors'][0], '#4889DF')
        self.assertEqual(theme.theme_name('Claro (GraphoriText)'), 'Claro')       # temas com nomes antigos voltam ao padrão
        with tempfile.TemporaryDirectory() as d:
            p = Project(); p.data['rows'] = [dict(ID='1', Texto='um texto')]; p.ensure_uids(); path = Path(d) / f'antigo.{LEGACY.lower()}'; p.save(path)
            raw = json.loads(path.read_text(encoding='utf-8')); self.assertEqual(raw['format'], 'GRAPHORITEXT')
            raw['format'] = LEGACY; path.write_text(json.dumps(raw), encoding='utf-8')
            self.assertEqual(Project.load(path).data['rows'][0]['Texto'], 'um texto')

    def test_communities_and_declutter(self):
        import chart_styles as S
        comm = S.communities(list('abcdef'), [('a', 'b', 5), ('b', 'c', 5), ('a', 'c', 5), ('d', 'e', 5), ('e', 'f', 5), ('d', 'f', 5), ('c', 'd', 0.1)])
        self.assertEqual(comm['a'], comm['b']); self.assertEqual(comm['d'], comm['f']); self.assertNotEqual(comm['a'], comm['d'])
        pos = {t: (100 + i, 100) for i, t in enumerate('abcdef')}
        boxes = {t: (-5, -8, 60, 8) for t in pos}
        out, left = S._declutter(pos, boxes, (0, 0, 1000, 700))
        self.assertEqual(left, 0)
        for i, a in enumerate('abcdef'):
            for b in 'abcdef'[i + 1:]:
                ox = min(out[a][0], out[b][0]) + 60 - (max(out[a][0], out[b][0]) - 5)
                oy = min(out[a][1], out[b][1]) + 8 - (max(out[a][1], out[b][1]) - 8)
                self.assertFalse(ox > 1 and oy > 1, (a, b))

    def test_svg_with_glyphs_transforms_and_paths(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 200 100">'
               '<defs><symbol id="glyph0-1"><path d="M0 0 L5 0 L5 5 Z"/></symbol></defs>'
               '<g transform="translate(10,20) scale(2)"><circle cx="5" cy="5" r="2" fill="rgb(255,0,0)"/>'
               '<path d="m 0 0 l 10 0 c 1 1 2 2 3 3 z" stroke="#00f" fill="none"/></g>'
               '<use xlink:href="#glyph0-1" x="50" y="50"/><foreignObject/></svg>')
        els, rep = G.from_svg(svg)
        circle = next(e for e in els if e['type'] == 'ellipse')
        self.assertAlmostEqual(circle['x'], 20); self.assertAlmostEqual(circle['geometry'][2], 8); self.assertEqual(circle['fill'], '#ff0000')
        self.assertEqual(rep['glyph_text'], 1); self.assertIn('foreignObject', rep['unsupported'])
        segs = G.parse_path('m 0 0 l 10 0 c 1 1 2 2 3 3 z')
        self.assertEqual(segs[2], ('C', 11, 1, 12, 2, 13, 3))


if __name__ == '__main__':
    unittest.main()
