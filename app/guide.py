"""Textos da faixa "Próxima etapa": onde o usuário está e o que fazer agora.

Cada função recebe a janela principal e devolve (texto, rótulo do botão, ação).
O texto depende do estado real do projeto; nada aqui altera dados.
"""


def guide(w, key):
    p = w.project; d = p.data
    if key == 'home':
        return ('', None, None)
    if not d['rows'] and key not in ('charts', 'logs', 'decisions', 'revisions'):
        return ('<b>Nenhum corpus carregado.</b> Comece importando o material que você tem (documentos, tabela ou corpus do IRaMuTeQ).',
                'Importar material', w.import_material)
    st, det = p.preparation_state()
    go = w.go
    if key == 'corpus':
        if not d.get('language'):
            nxt = ('<b>Próxima etapa:</b> informar o idioma do corpus.', 'Informar idioma', w.change_language)
        elif st != 'válida':
            nxt = ('<b>Próxima etapa:</b> revisar os termos compostos.', 'Ir para Compostos', lambda: go('compounds'))
        elif not p.errors_indicated():
            nxt = ('<b>Próxima etapa:</b> indicar possíveis erros de redação.', 'Indicar erros de redação', lambda: go('normalization'))
        else:
            nxt = ('<b>Próxima etapa:</b> escolher a análise.', 'Escolher análise', lambda: go('analysis'))
        return (f'<b>Confira seus {len(d["rows"])} textos.</b> Cada linha é um texto. Duplo clique edita uma célula; no Texto, abre o texto completo. '
                + nxt[0], nxt[1], nxt[2])
    if key == 'vocab':
        if st != 'válida':
            return ('<b>Esta é a lista de todas as palavras do corpus</b>, com quantas vezes aparecem e em quantos textos. '
                    'Os <b>termos compostos ainda não foram revisados</b>: expressões como "saúde da família" aparecem como palavras separadas. '
                    'Para salvar a lista, use <b>Exportar CSV / XLSX / TXT</b>. Para analisar, revise os compostos primeiro.',
                    'Revisar compostos', lambda: go('compounds'))
        return ('<b>Lista de todas as palavras do corpus preparado</b> (compostos unidos por _). É só consulta: '
                'a escolha das palavras de uma análise é feita ao configurar a análise.', 'Escolher análise', lambda: go('analysis'))
    if key == 'compounds':
        comp = d['compounds']
        if st == 'desatualizada':
            return (f'<b>Os textos mudaram depois da preparação.</b> {det}', 'Reaplicar compostos', w.compounds.prepare)
        if st == 'válida':
            if not p.errors_indicated():
                return ('<b>Pronto: compostos aplicados.</b> Próxima etapa: indicar possíveis <b>erros de redação</b> (antes das stopwords e da análise).',
                        'Indicar erros de redação', lambda: go('normalization'))
            return ('<b>Pronto: compostos aplicados</b> e erros de redação já indicados. Próxima etapa: escolher a análise.',
                    'Escolher análise', lambda: go('analysis'))
        confirmed = sum(1 for r in comp['review'].values() if r.get('Decisão') == 'Confirmado')
        if comp['scan'] is None and not confirmed:
            return ('<b>Etapa 1 de 3:</b> clique em <b>Varrer corpus completo</b> para encontrar combinações de palavras que se repetem '
                    '(você também pode digitar um termo seu e clicar em Adicionar termo).', 'Varrer agora', w.compounds.scan)
        return (f'<b>Etapa 2 de 3:</b> marque <b>Confirmar</b> nos compostos que fazem sentido para a sua pesquisa '
                f'(clique numa linha para ver os trechos à direita). Confirmados até agora: <b>{confirmed}</b>. '
                '<b>Etapa 3:</b> clique em <b>Confirmar e preparar corpus</b>.', 'Confirmar e preparar', w.compounds.prepare)
    if key == 'normalization':
        if st != 'válida':
            return ('Esta etapa vem <b>depois dos compostos</b>.', 'Ir para Compostos', lambda: go('compounds'))
        sug = d['normalization']['suggestions']
        if not p.errors_indicated():
            return ('<b>Etapa obrigatória antes das stopwords:</b> clique em <b>Detectar sugestões</b> para o programa indicar possíveis erros de '
                    'redação e variantes (ex.: "saude" e "saúde"). As sugestões não mudam nada até você decidir.',
                    'Detectar agora', w.normalization.detect)
        prov = [s for s in sug if s['Categoria'] != 'Termo raro']
        pend = sum(1 for s in prov if s['Decisão'] == 'Pendente'); app_ = sum(1 for s in sug if s['Decisão'] == 'Aplicar')
        if app_:
            return (f'Indicação feita. Marcadas para aplicar: <b>{app_}</b> (pendentes: {pend}). Clique em <b>Validar e aplicar regras</b>; '
                    'depois siga para a análise, onde as stopwords serão indicadas.', 'Validar e aplicar', w.normalization.apply)
        return (f'<b>Indicação feita</b>: {len(prov)} possíveis erros/variantes (termos raros à parte, no filtro). Marque como <b>Aplicar</b> as correções que deseja '
                '(e clique em Validar e aplicar regras) ou siga sem corrigir. Próxima etapa: escolher a análise — lá as stopwords serão indicadas.',
                'Escolher análise', lambda: go('analysis'))
    if key == 'verify':
        return ('Clique em <b>Verificar</b> para conferir IDs, textos e variáveis. Sem bloqueios, use <b>Exportar corpus IRaMuTeQ</b>.',
                'Verificar agora', w.verify.verify)
    if key == 'kwic':
        return ('Digite uma palavra ou expressão e clique em <b>Buscar no texto integral</b> para ver cada ocorrência no contexto.', None, None)
    if key == 'stats':
        return ('Contagens gerais do corpus. <b>Relatório TXT</b> gera o relatório padrão para documentar o estudo.', None, None)
    if key == 'analysis':
        blockers = p.analysis_blockers()
        if blockers:
            target = 'compounds' if st != 'válida' else 'normalization'
            fn = w.change_language if not d.get('language') else (lambda: go(target))
            label = 'Informar idioma' if not d.get('language') else ('Ir para Compostos' if target == 'compounds' else 'Indicar erros de redação')
            return ('<b>Antes de analisar:</b> ' + ' '.join(blockers), label, fn)
        return ('Escolha um método e clique em <b>Configurar e executar</b>. As palavras escolhidas valem só para essa execução.', None, None)
    if key == 'results':
        if not d['analyses']:
            return ('Nenhuma análise executada ainda.', 'Escolher análise', lambda: go('analysis'))
        return ('Clique numa execução para ver as tabelas abaixo. <b>Abrir gráfico</b> leva à tela Gráficos; cada tabela tem botão de exportar.', None, None)
    if key == 'charts':
        if not d['charts']:
            return ('Os gráficos aparecem aqui depois de executar uma análise. Também é possível importar um gráfico de outro programa.',
                    'Escolher análise', lambda: go('analysis'))
        return ('Escolha um gráfico na lista. <b>Abrir no editor</b> abre a janela de edição, com os modelos de estilo (Nature, Science, '
                'minimalista, escuro…), cores, fontes, camadas e ferramentas de desenho. Para salvar, <b>Exportar SVG</b>, <b>PNG</b> ou <b>PDF</b>.',
                'Abrir no editor', lambda: w.editor_window.open(w.editor.chart))
    texts = {'logs': 'Registro automático de tudo o que foi feito no projeto.',
             'decisions': 'Registre aqui as justificativas metodológicas. O programa não escreve justificativas por você.',
             'revisions': 'Versões guardadas do corpus. Selecione uma linha para exportar exatamente o corpus usado.'}
    return (texts.get(key, ''), None, None)
