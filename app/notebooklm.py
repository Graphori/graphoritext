"""Integração OPCIONAL com o NotebookLM (Google) por arquivos TXT.

O GraphoriText não envia nada a serviços externos: ele só gera e lê arquivos que o
pesquisador decide levar ao NotebookLM. Os prompts são mostrados para cópia
junto com o aviso de privacidade.
"""
import re
from pathlib import Path

AVISO_IA = ('Atenção ao uso de IA externa: antes de enviar o documento ao NotebookLM, verifique se ele contém dados pessoais, sensíveis ou sigilosos. A decisão de compartilhamento e a adoção das medidas necessárias de anonimização e autorização são de responsabilidade do usuário.')

PROMPT_CORPUS = 'Analise somente o documento selecionado e prepare um arquivo TXT UTF-8 para importação no GraphoriText.\n\nO documento contém várias unidades textuais, como entrevistas, artigos, capítulos ou outros registros. Identifique seus limites e organize cada unidade com um identificador único (ID).\n\nREGRAS OBRIGATÓRIAS\n1. Preserve integralmente o conteúdo textual e a ordem das unidades. Não resuma, reescreva, corrija, traduza, complete ou exclua conteúdo. Preserve falas do entrevistador, títulos, notas e referências.\n2. Preserve os IDs existentes, inclusive zeros iniciais. Use no ID do cabeçalho somente letras, números, hífen ou sublinhado. Se precisar adaptar um ID, registre a correspondência entre o original e o adaptado na mensagem de entrega.\n3. Quando não houver IDs, mas as unidades estiverem claramente delimitadas, atribua IDs sequenciais: 001, 002, 003 etc. Informe que esses IDs foram gerados.\n4. Não considere automaticamente títulos, subtítulos, falas ou quebras de página como início de uma nova unidade.\n5. Se houver limites ambíguos, IDs repetidos ou trechos ilegíveis, não adivinhe nem gere uma versão definitiva. Apresente as pendências e solicite esclarecimento.\n6. Não acrescente variáveis, comentários, citações automáticas do NotebookLM ou explicações dentro do arquivo.\n\nFORMATO DE SAÍDA\nAntes de cada unidade, insira o cabeçalho em uma linha própria, seguido do texto integral:\n\n**** *id_001\nTexto integral da primeira unidade.\n\n**** *id_002\nTexto integral da segunda unidade.\n\nUse exatamente quatro asteriscos no início do cabeçalho e um asterisco antes de id_. Não coloque os cabeçalhos dentro de blocos Markdown.\n\nSe a fonte for uma tabela, utilize a coluna de identificação e a coluna de texto explicitamente indicadas. Não incorpore outras colunas ao texto. Se essa definição estiver ausente ou ambígua, solicite esclarecimento.\n\nENTREGA\nDisponibilize um único arquivo para download chamado corpus_preparado_GraphoriText.txt. Na mensagem de entrega, informe o total de unidades, os IDs utilizados e eventuais adaptações. Não afirme que o arquivo foi criado se não houver download disponível; nesse caso, informe a limitação.\n\nSe o documento exceder sua capacidade de processamento, informe isso e solicite sua divisão em partes. Não entregue uma saída parcial como se estivesse completa.'

PROMPT_TRIAGEM = 'Analise apenas o TXT de sugestões do GraphoriText selecionado. Avalie variantes gráficas e morfológicas, termos compostos e termos raros que possam precisar de correção ou unificação no contexto fornecido.\n\nDistinga:\n- Variantes gráficas: formas separadas, juntas, com hífen ou sublinhado (exemplo ilustrativo: red pill, redpill, red-pill, red_pill).\n- Variantes morfológicas: flexões como singular/plural ou gênero. Não reúna automaticamente termos cujas diferenças sejam relevantes para a pesquisa.\n- Termos compostos (categoria "Termo composto"/"Aglutinação"): duas palavras com associação estatística forte. Confirme se formam uma expressão real; prefira sublinhado, não una todo bigrama automaticamente.\n- Termos raros (categoria "Termo raro"): frequência muito baixa, sem par semelhante encontrado automaticamente. Avalie pelo contexto se é um termo legítimo (nome próprio, termo técnico) — mantenha sem alterar o destino — ou um possível erro de digitação/OCR sem correção óbvia no corpus; na dúvida, mantenha para revisão humana.\n- Termos distintos e erros de OCR: não confunda semelhança de letras com identidade semântica.\n\nUse somente frequências, formas e trechos presentes no arquivo. Não invente ocorrências nem complete o corpus. O exemplo Red Pill não é uma lista fixa de termos a corrigir.\n\nPara cada sugestão, avalie a equivalência no contexto. Mantenha para revisão humana as sugestões plausíveis ou incertas e explique o motivo. Descarte correspondências espúrias evidentes. Para variantes do mesmo grupo, proponha o mesmo destino canônico. Prefira sublinhado nos termos compostos; não una todo bigrama automaticamente. Se o contexto não for suficiente, registre essa limitação e mantenha a decisão para o pesquisador.\n\nDevolva um arquivo TXT UTF-8 para download, chamado variantes_filtradas_GraphoriText.txt, com um bloco por sugestão, mantendo o ID recebido:\n=== GraphoriText_REVISAO_FILTRADA_V1 ===\n[SUGESTAO]\nID_SUGESTAO: N1a2b3c4d5e\nMANTER: SIM\nDESTINO_RECOMENDADO: forma_canonica\nMOTIVO_TRIAGEM: Justificativa baseada nos trechos apresentados.\n[/SUGESTAO]\n=== FIM_GraphoriText_REVISAO_FILTRADA_V1 ===\n\nUse MANTER: NAO para sugestões descartadas. Não altere o ID nem a forma original de uma sugestão. Não crie IDs ou sugestões ausentes no arquivo. Não aplique substituições ao corpus nem marque decisões como aceitas. O GraphoriText recuperará as frequências e os dados originais, e todas as sugestões mantidas ficarão pendentes de revisão humana. Se não puder gerar download, informe essa limitação.'

PROMPT_FICHA_BIBLIOMETRICA = 'Analise **apenas UMA fonte/PDF selecionada por vez**.\n\nExtraia o máximo possível de dados bibliográficos, bibliométricos, metodológicos e temáticos presentes no documento. **Não use conhecimento externo, não invente informações e não faça suposições.** Quando um dado não estiver disponível, registre `NÃO INFORMADO`.\n\nAo final, **gere um arquivo `.txt` para download**, em vez de apenas exibir o resultado no chat. Use sempre exatamente a mesma estrutura:\n\n=== INÍCIO DO REGISTRO ===\n\n[IDENTIFICAÇÃO]\nTIPO_DOCUMENTO:\nTITULO:\nSUBTITULO:\nIDIOMA:\nAUTORES:\nORCID:\nAFILIACOES:\nPAIS_AFILIACOES:\nAUTOR_CORRESPONDENTE:\n\n[DADOS BIBLIOGRÁFICOS]\nANO:\nDATA_PUBLICACAO:\nPERIODICO_OU_OBRA:\nEDITORA:\nLOCAL:\nVOLUME:\nNUMERO:\nEDICAO:\nPAGINAS:\nDOI:\nISBN:\nISSN:\nURL:\n\n[CONTEÚDO]\nRESUMO:\nPALAVRAS_CHAVE:\nOBJETIVO:\nQUESTAO_PESQUISA:\nTEMAS_CENTRAIS:\nCONCEITOS_PRINCIPAIS:\nREFERENCIAL_TEORICO:\nAUTORES_TEORICOS:\n\n[METODOLOGIA]\nTIPO_ESTUDO:\nABORDAGEM:\nDESENHO:\nLOCAL_ESTUDO:\nPAIS_ESTUDO:\nPERIODO:\nPOPULACAO:\nAMOSTRA:\nTAMANHO_AMOSTRA:\nCOLETA_DADOS:\nINSTRUMENTOS:\nFONTES_DADOS:\nVARIAVEIS_OU_CATEGORIAS:\nMETODO_ANALISE:\nSOFTWARES:\nASPECTOS_ETICOS:\n\n[RESULTADOS]\nPRINCIPAIS_RESULTADOS:\nDADOS_QUANTITATIVOS:\nACHADOS_QUALITATIVOS:\nCONCLUSOES:\nLIMITACOES:\nRECOMENDACOES:\n\n[OUTROS DADOS]\nFINANCIAMENTO:\nCONFLITOS_INTERESSE:\nNUMERO_TOTAL_REFERENCIAS:\n\n[REFERÊNCIAS]\n\nExtraia **TODAS as referências bibliográficas** do documento, sem omitir nenhuma.\n\nPara cada referência use:\n\nREFERENCIA_001\nAUTORES:\nANO:\nTITULO:\nFONTE:\nVOLUME:\nNUMERO:\nPAGINAS:\nEDITORA:\nDOI:\nISBN:\nURL:\nREFERENCIA_COMPLETA:\n\nRepita até a última referência.\n\n[OBSERVAÇÕES]\nINFORMACOES_ADICIONAIS:\nDADOS_DUVIDOSOS_OU_ILEGIVEIS:\n\n=== FIM DO REGISTRO ===\n\nPreserve nomes, títulos, DOI, ISBN, URLs e demais dados exatamente como aparecem na fonte.\n\nNo final, crie e disponibilize **um único arquivo `.txt` para download**, preferencialmente nomeado como `Registro_[número do pdf com três digitos].txt`.'


def export_suggestions(path, suggestions, rows, contexts_per_item=3):
    """TXT estruturado com IDs estáveis e trechos do corpus (ver AVISO_IA)."""
    from preparation import contexts
    lines = ['=== GRAPHORITEXT_SUGESTOES_NORMALIZACAO_V1 ===', f'TOTAL_SUGESTOES: {len(suggestions)}',
             'FINALIDADE: avaliar variantes, possíveis erros, aglutinações e termos raros; nenhuma decisão é automática',
             'PRIVACIDADE: contém trechos do corpus; avalie dados sensíveis antes de enviar a IA externa.', '',
             '[INSTRUCOES_PARA_NOTEBOOKLM]', PROMPT_TRIAGEM, '[/INSTRUCOES_PARA_NOTEBOOKLM]', '']
    for s in suggestions:
        found = contexts(rows, s['Forma'], limit=contexts_per_item * 4)
        seen = set(); ctx = []
        for h in found['hits']:
            if h['ID'] in seen:
                continue
            seen.add(h['ID']); ctx.append(f"ID={h['ID']}; trecho=…{h['Esquerda']} [{h['Ocorrência']}] {h['Direita']}…")
            if len(ctx) >= contexts_per_item:
                break
        from normalization import destination
        lines += ['[SUGESTAO]', f"ID_SUGESTAO: {s['ID']}", f"CATEGORIA: {s['Categoria']}", f"ORIGINAL: {s['Forma']}",
                  f"DESTINO_SUGERIDO: {destination(s)}", f"FREQUENCIA: {s['Frequência']}", f"EVIDENCIA: {s['Evidência']}",
                  *[f'CONTEXTO_{n}: {t}' for n, t in enumerate(ctx, 1)], '[/SUGESTAO]', '']
    lines.append('=== FIM_GRAPHORITEXT_SUGESTOES_NORMALIZACAO_V1 ===')
    Path(path).write_text('\n'.join(lines), encoding='utf-8')
    return Path(path)


def _key(k):
    import unicodedata
    return re.sub(r'[^a-z0-9]+', '_', unicodedata.normalize('NFKD', k).encode('ascii', 'ignore').decode().lower()).strip('_')


def import_filter(path, suggestions):
    """Lê o retorno filtrado. Marca cada sugestão (sem apagar nenhuma) com a
    triagem externa; decisões permanecem do pesquisador. Valida IDs e formas."""
    text = Path(path).read_text(encoding='utf-8-sig', errors='replace')
    blocks = re.findall(r'\[SUGESTAO\](.*?)\[/SUGESTAO\]', text, flags=re.I | re.S)
    if not blocks:
        raise ValueError('Nenhum bloco [SUGESTAO] ... [/SUGESTAO] encontrado no TXT.')
    by_id = {s['ID']: s for s in suggestions}
    parsed = []; seen = set()
    for b in blocks:
        f = {}
        for line in b.splitlines():
            if ':' in line:
                k, v = line.split(':', 1); f[_key(k)] = v.strip()
        ident = f.get('id_sugestao') or f.get('id', '')
        if ident not in by_id:
            raise ValueError(f'ID de sugestão desconhecido: {ident or "ausente"}. Use o TXT exportado desta detecção.')
        if ident in seen:
            raise ValueError(f'Sugestão {ident} repetida no retorno da IA.')
        seen.add(ident)
        s = by_id[ident]
        if f.get('original') and ' '.join(f['original'].lower().split()) != s['Forma']:
            raise ValueError(f'A forma original de {ident} foi alterada no retorno. Corrija o TXT antes de importar.')
        keep = _key(f.get('manter', 'sim')) not in ('nao', 'no', 'false', '0', 'remover', 'descartar')
        parsed.append((s, keep, f.get('destino_recomendado') or f.get('destino') or '', f.get('motivo_triagem') or f.get('motivo') or ''))
    for s, keep, dest, motivo in parsed:
        s['Triagem externa'] = ('Manter' if keep else 'Descartar') + (f' → {dest}' if keep and dest else '') + (f' — {motivo}' if motivo else '') + ' [NotebookLM]'
    return dict(read=len(parsed), keep=sum(1 for p in parsed if p[1]), discard=sum(1 for p in parsed if not p[1]),
                not_returned=len(suggestions) - len(parsed))
