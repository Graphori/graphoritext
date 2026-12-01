"""Conversão de fichas TXT/ZIP (NotebookLM) em XLSX bibliométrico.

Não altera o projeto.
"""
from __future__ import annotations

import hashlib
import os
import re
import tempfile
import zipfile
from pathlib import Path

from fichas import _ascii, valor_ausente

ALIASES = {
    'ANO': 'ANO_PUBLICACAO', 'ORCID': 'ORCID_AUTORES',
    'AFILIACOES': 'AFILIACOES_INSTITUCIONAIS', 'LOCAL': 'LOCAL_PUBLICACAO',
    'RESUMO': 'RESUMO_ORIGINAL', 'OBJETIVO': 'OBJETIVO_PRINCIPAL',
    'AUTORES_TEORICOS': 'AUTORES_TEORICOS_PRINCIPAIS', 'DESENHO': 'DESENHO_METODOLOGICO',
    'PERIODO': 'PERIODO_COLETA', 'COLETA_DADOS': 'TECNICAS_COLETA',
    'VARIAVEIS_OU_CATEGORIAS': 'VARIAVEIS_CATEGORIAS_ANALISADAS',
    'SOFTWARES': 'SOFTWARES_UTILIZADOS', 'DADOS_QUANTITATIVOS': 'DADOS_QUANTITATIVOS_RELEVANTES',
    'ACHADOS_QUALITATIVOS': 'ACHADOS_QUALITATIVOS_RELEVANTES',
    'INFORMACOES_ADICIONAIS': 'INFORMACOES_ADICIONAIS_RELEVANTES',
    'DADOS_DUVIDOSOS_OU_ILEGIVEIS': 'DADOS_ILEGIVEIS_OU_DUVIDOSOS',
    'CONCEITOS_PRINCIPAL': 'CONCEITOS_PRINCIPAIS', 'CONCEITOS_PRINCIPAI': 'CONCEITOS_PRINCIPAIS', 'CONCEITOS_PRINCIPIS': 'CONCEITOS_PRINCIPAIS',
    'PRINCIPAL_RESULTADOS': 'PRINCIPAIS_RESULTADOS',
}
SUBSTANTIVOS = '''TITULO SUBTITULO RESUMO_ORIGINAL PALAVRAS_CHAVE OBJETIVO_PRINCIPAL
OBJETIVOS_SECUNDARIOS QUESTAO_PESQUISA TEMAS_CENTRAIS CONCEITOS_PRINCIPAIS
REFERENCIAL_TEORICO POPULACAO AMOSTRA FONTES_DADOS VARIAVEIS_CATEGORIAS_ANALISADAS
PRINCIPAIS_RESULTADOS PRINCIPAIS_CATEGORIAS_OU_TEMAS ACHADOS_QUALITATIVOS_RELEVANTES CONCLUSOES'''.split()

# Mesma ordem de colunas do modelo fornecido; novos campos são acrescentados ao final.
COLUNAS_BASE = ['ARQUIVO_ORIGEM', 'ID_IRAMUTEQ', 'TITULO', 'CODIGO_IRAMUTEQ', 'TEXTO_RESUMO_IRAMUTEQ', 'BLOCO_RESUMO_IRAMUTEQ', 'DUPLICADO_DE', 'ANO_IRAMUTEQ', 'TIPO_IRAMUTEQ', 'ABORDAGEM_IRAMUTEQ', 'IDIOMA_IRAMUTEQ', 'REDPILL_IRAMUTEQ', 'INCEL_IRAMUTEQ', 'MACHOSFERA_IRAMUTEQ', 'RESUMO_IRAMUTEQ', 'COPIA_IRAMUTEQ', 'TIPO_DOCUMENTO', 'SUBTITULO', 'TITULO_TRADUZIDO', 'IDIOMA', 'AUTORES', 'ORCID_AUTORES', 'AFILIACOES_INSTITUCIONAIS', 'PAIS_AFILIACOES', 'AUTOR_CORRESPONDENTE', 'EMAIL_CORRESPONDENTE', 'ANO_PUBLICACAO', 'DATA_PUBLICACAO', 'PERIODICO_OU_OBRA', 'EDITORA', 'LOCAL_PUBLICACAO', 'VOLUME', 'NUMERO', 'EDICAO', 'PAGINAS', 'CAPITULO', 'ORGANIZADORES_EDITORES', 'EVENTO', 'LOCAL_EVENTO', 'DOI', 'ISBN', 'ISSN', 'URL', 'OUTROS_IDENTIFICADORES', 'RESUMO_ORIGINAL', 'PALAVRAS_CHAVE', 'OBJETIVO_PRINCIPAL', 'OBJETIVOS_SECUNDARIOS', 'QUESTAO_PESQUISA', 'HIPOTESES', 'TEMAS_CENTRAIS', 'CONCEITOS_PRINCIPAIS', 'AUTORES_TEORICOS_PRINCIPAIS', 'REFERENCIAL_TEORICO', 'TIPO_ESTUDO', 'ABORDAGEM', 'DESENHO_METODOLOGICO', 'LOCAL_ESTUDO', 'PAIS_ESTUDO', 'PERIODO_COLETA', 'POPULACAO', 'AMOSTRA', 'TAMANHO_AMOSTRA', 'CRITERIOS_INCLUSAO', 'CRITERIOS_EXCLUSAO', 'TECNICAS_COLETA', 'INSTRUMENTOS', 'FONTES_DADOS', 'VARIAVEIS_CATEGORIAS_ANALISADAS', 'METODO_ANALISE', 'SOFTWARES_UTILIZADOS', 'ASPECTOS_ETICOS', 'PRINCIPAIS_RESULTADOS', 'PRINCIPAIS_CATEGORIAS_OU_TEMAS', 'DADOS_QUANTITATIVOS_RELEVANTES', 'ACHADOS_QUALITATIVOS_RELEVANTES', 'CONCLUSOES', 'LIMITACOES', 'RECOMENDACOES', 'AGENDA_PESQUISA_FUTURA', 'FINANCIAMENTO', 'AGENCIA_FINANCIADORA', 'CONFLITOS_INTERESSE', 'AGRADECIMENTOS', 'NUMERO_TOTAL_REFERENCIAS', 'PERIODO_DAS_REFERENCIAS', 'REFERENCIAS_MAIS_RECENTES', 'REFERENCIAS_MAIS_ANTIGAS', 'INFORMACOES_ADICIONAIS_RELEVANTES', 'DADOS_ILEGIVEIS_OU_DUVIDOSOS', 'N_REFERENCIAS_EXTRAIDAS', 'CONFERENCIA_REFERENCIAS', 'GRUPO_DUPLICATA', 'AJUSTES_CAMPOS', 'OBSERVACOES_IMPORTACAO', 'SHA256']
COLUNAS_REF = ['ARQUIVO_ORIGEM', 'ID_IRAMUTEQ', 'REFERENCIA_ID', 'CODIGO_IRAMUTEQ', 'ANO_REFERENCIA_IRAMUTEQ', 'AUTORES', 'ANO', 'TITULO', 'FONTE_PERIODICO_LIVRO', 'VOLUME', 'NUMERO', 'PAGINAS', 'EDITORA', 'LOCAL', 'DOI', 'ISBN', 'URL', 'REFERENCIA_COMPLETA_ORIGINAL', 'ISSN', 'EDICAO', 'LINHA_ORIGEM', 'DUPLICADO_DE']


class ConversaoCancelada(Exception):
    pass


def _verificar(cancelar):
    if cancelar is not None and cancelar.is_set():
        raise ConversaoCancelada('Conversão cancelada. O arquivo de destino foi preservado.')


def _decodificar(dados):
    if dados.startswith((b'\xff\xfe', b'\xfe\xff')):
        return dados.decode('utf-16'), 'utf-16'
    try:
        return dados.decode('utf-8-sig'), 'utf-8'
    except UnicodeDecodeError:
        return dados.decode('cp1252'), 'cp1252'


def ler_registro(dados: bytes, nome: str) -> dict:
    texto, encoding = _decodificar(dados)
    # XML do XLSX não admite certos controles. Preserve-os como escapes legíveis.
    controles = re.findall(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', texto)
    texto = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', lambda m: '\\u%04x' % ord(m.group()), texto)
    campos, refs, ajustes, notas = {}, [], [], []
    if controles:
        notas.append('Controles incompatíveis com XLSX preservados como escapes: ' + ', '.join(sorted(set('\\u%04x' % ord(c) for c in controles))))
    destino = campos
    atual = None
    buffer = []
    secao_refs = False

    def fechar():
        nonlocal atual, buffer
        if atual:
            valor = '\n'.join(buffer).strip()
            if atual in destino and destino[atual] != valor:
                destino[atual] += '\n' + valor
                notas.append(f'Campo repetido {atual}: valores preservados juntos.')
            else:
                destino[atual] = valor
        atual, buffer = None, []

    for n, linha in enumerate(texto.splitlines(), 1):
        limpa = linha.strip()
        # Aceita marcadores Markdown, sem alterar o conteúdo dos valores.
        msec = re.fullmatch(r'\[([^\]]+)\]', limpa)
        if msec:
            fechar()
            secao_refs = _ascii(msec.group(1)).upper().startswith('REFERENCIAS')
            destino = campos
            continue
        if limpa.startswith('==='):
            fechar(); continue
        mref = re.fullmatch(r'REFERENCIA[_\s]*(\d+)\s*:?', limpa, re.I)
        if mref:
            fechar(); secao_refs = True
            destino = {'REFERENCIA_ID': mref.group(1).zfill(3), 'LINHA_ORIGEM': n}
            refs.append(destino)
            continue
        m = re.match(r'^([A-ZÁÀÂÃÉÊÍÓÔÕÚÇ0-9_]+)\s*:\s*(.*)$', limpa)
        if m:
            fechar()
            chave = _ascii(m.group(1)).upper()
            aliases = {'FONTE': 'FONTE_PERIODICO_LIVRO', 'REFERENCIA_COMPLETA': 'REFERENCIA_COMPLETA_ORIGINAL'} if secao_refs else ALIASES
            nova = aliases.get(chave, chave)
            if nova != chave:
                ajustes.append(f'{chave} → {nova}')
            if secao_refs and destino is campos:
                notas.append(f'Linha {n}: campo de referência sem REFERENCIA_nnn: {limpa}')
                continue
            atual, buffer = nova, [m.group(2)]
        elif limpa:
            if atual:
                buffer.append(linha)
            else:
                notas.append(f'Linha {n}: {linha}')
    fechar()
    if not campos or not any(k in campos for k in ('TITULO', 'TIPO_DOCUMENTO', 'RESUMO_ORIGINAL')):
        raise ValueError(f'{nome}: nenhuma ficha bibliométrica reconhecida. Confira o formato TXT.')
    if encoding != 'utf-8':
        notas.append(f'Codificação lida: {encoding}.')
    return {'campos': campos, 'referencias': refs, 'ajustes': '; '.join(dict.fromkeys(ajustes)),
            'notas': '\n'.join(notas), 'sha': hashlib.sha256(dados).hexdigest()}


def _ano(valor):
    return str(valor).strip() if re.fullmatch(r'\d{4}', str(valor).strip()) else 'ni'


def _tipo(valor):
    v = _ascii(valor).lower()
    for palavras, categoria in [
        (('evento', 'anais', 'congresso'), 'evento'), (('capitulo',), 'capitulo'),
        (('relatorio',), 'relatorio'), (('dissertacao',), 'dissertacao'),
        (('tese',), 'tese'), (('tcc', 'conclusao de curso', 'monografia'), 'tcc'),
        (('resenha',), 'resenha'), (('livro', 'coletanea'), 'livro'), (('artigo',), 'artigo')]:
        if any(p in v for p in palavras):
            return categoria
    return 'ni'


def _abordagem(valor):
    v = _ascii(valor).lower()
    quali, quanti = 'qualitativ' in v, 'quantitativ' in v
    if 'mista' in v or 'mistos' in v or (quali and quanti):
        return 'mista'
    return 'quali' if quali else 'quanti' if quanti else 'ni'


def _idioma(valor):
    v = _ascii(valor).lower().strip()
    for palavras, codigo in [(('portugues', 'portuguese', 'pt'), 'pt'), (('ingles', 'english', 'en'), 'en'),
                             (('espanhol', 'spanish', 'es'), 'es'), (('frances', 'french', 'fr'), 'fr')]:
        if v in palavras or any(v.startswith(p) for p in palavras if len(p) > 2):
            return codigo
    return 'ni'


def _ordem(nome):
    m = re.search(r'\d+', Path(nome).stem)
    return (int(m.group()) if m else 10**12, bool(re.search(r'\(\d+\)', nome)), nome.casefold())


def converter_txts_xlsx(caminhos, destino, progresso=None, cancelar=None):
    """Callbacks (percentual, mensagem) ocorrem na thread chamadora, nunca no Tk."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    def informar(p, mensagem):
        _verificar(cancelar)
        if progresso:
            progresso(p, mensagem)

    entradas = []
    informar(0, 'Localizando TXT nos arquivos selecionados…')
    # Não extrai ZIP em disco; caminhos internos permanecem apenas como origem.
    for arquivo in caminhos:
        _verificar(cancelar)
        p = Path(arquivo)
        if p.suffix.lower() == '.zip':
            with zipfile.ZipFile(p) as z:
                for item in z.infolist():
                    if not item.is_dir() and item.filename.lower().endswith('.txt') and not item.filename.startswith('__MACOSX/'):
                        if item.file_size > 32 * 1024 * 1024:
                            raise ValueError(f'{p.name}: {item.filename} excede o limite de 32 MiB por TXT.')
                        entradas.append((p, item.filename, item))
        elif p.suffix.lower() == '.txt':
            if p.stat().st_size > 32 * 1024 * 1024:
                raise ValueError(f'{p.name} excede o limite de 32 MiB por TXT.')
            entradas.append((p, p.name, None))
        else:
            raise ValueError(f'Formato não suportado: {p.name}')
    if not entradas:
        raise ValueError('Nenhum TXT encontrado nos arquivos selecionados.')
    entradas.sort(key=lambda e: _ordem(Path(e[1]).name))
    registros, referencias, hashes, ids = [], [], {}, set()
    for i, (p, nome_interno, info) in enumerate(entradas, 1):
        informar(5 + 55 * (i - 1) / len(entradas), f'Lendo {i}/{len(entradas)}: {nome_interno}')
        if info is not None:
            with zipfile.ZipFile(p) as z:
                dados = z.read(info)
        else:
            dados = p.read_bytes()
        nome = Path(nome_interno).name
        ficha = ler_registro(dados, nome)
        c = ficha['campos']
        m = re.search(r'\d+', Path(nome).stem)
        ident_base = 'registro' + m.group().zfill(3) if m else re.sub(r'[^a-z0-9]', '', _ascii(Path(nome).stem).lower()) or 'registro'
        ident, copia_num = ident_base, 0
        while ident in ids:
            copia_num += 1
            ident = f'{ident_base}copia{copia_num}'
        ids.add(ident)
        anterior = hashes.get(ficha['sha'])
        row = dict(c)
        row.update(ARQUIVO_ORIGEM=nome, ID_IRAMUTEQ=ident, DUPLICADO_DE=anterior['ID_IRAMUTEQ'] if anterior else '',
                   GRUPO_DUPLICATA=anterior['ID_IRAMUTEQ'] if anterior else '', SHA256=ficha['sha'],
                   AJUSTES_CAMPOS=ficha['ajustes'], OBSERVACOES_IMPORTACAO=ficha['notas'],
                   ORIGEM_ENTRADA=str(p), CAMINHO_NO_ZIP=nome_interno if info else '')
        if anterior:
            anterior['GRUPO_DUPLICATA'] = anterior['ID_IRAMUTEQ']
        else:
            hashes[ficha['sha']] = row
        row.update(ANO_IRAMUTEQ=_ano(c.get('ANO_PUBLICACAO', '')), TIPO_IRAMUTEQ=_tipo(c.get('TIPO_DOCUMENTO', '')),
                   ABORDAGEM_IRAMUTEQ=_abordagem(c.get('ABORDAGEM', '')), IDIOMA_IRAMUTEQ=_idioma(c.get('IDIOMA', '')),
                   COPIA_IRAMUTEQ='duplicada' if anterior else 'original')
        substantivo = _ascii(' '.join(c.get(k, '') for k in SUBSTANTIVOS)).lower()
        for k, regex in [('REDPILL', r'\bred[\s_-]*pill\b'), ('INCEL', r'\bincels?\b'),
                         ('MACHOSFERA', r'\b(?:machosfera|manosfera|manosphere)\b')]:
            row[k + '_IRAMUTEQ'] = 'menc' if re.search(regex, substantivo) else 'nm'
        resumo = c.get('RESUMO_ORIGINAL', '')
        disponivel = not valor_ausente(resumo)
        row['RESUMO_IRAMUTEQ'] = 'disp' if disponivel else 'ni'
        row['TEXTO_RESUMO_IRAMUTEQ'] = re.sub(r'\s+', ' ', resumo.replace('*', ' ')).strip() if disponivel else ''
        variaveis = ['id', 'ano', 'tipo', 'abordagem', 'idioma', 'redpill', 'incel', 'machosfera', 'resumo', 'copia']
        valores = [ident] + [row[k.upper() + '_IRAMUTEQ'] for k in variaveis[1:]]
        row['CODIGO_IRAMUTEQ'] = '**** ' + ' '.join(f'*{k}_{v}' for k, v in zip(variaveis, valores))
        row['BLOCO_RESUMO_IRAMUTEQ'] = row['CODIGO_IRAMUTEQ'] + '\n' + row['TEXTO_RESUMO_IRAMUTEQ'] if disponivel else ''
        nrefs = len(ficha['referencias'])
        row['N_REFERENCIAS_EXTRAIDAS'] = nrefs
        declarado = c.get('NUMERO_TOTAL_REFERENCIAS', '').strip()
        row['CONFERENCIA_REFERENCIAS'] = ('Coincide' if int(declarado) == nrefs else f'Divergência: declarado {declarado}, listado {nrefs}') if declarado.isdigit() else 'Total declarado não inequívoco'
        registros.append(row)
        for ref in ficha['referencias']:
            ref.update(ARQUIVO_ORIGEM=nome, ID_IRAMUTEQ=ident, DUPLICADO_DE=row['DUPLICADO_DE'],
                       ANO_REFERENCIA_IRAMUTEQ=_ano(ref.get('ANO', '')), ORIGEM_ENTRADA=str(p),
                       CAMINHO_NO_ZIP=nome_interno if info else '')
            ref['CODIGO_IRAMUTEQ'] = row['CODIGO_IRAMUTEQ'] + f" *ref_{ref['REFERENCIA_ID']} *anoref_{ref['ANO_REFERENCIA_IRAMUTEQ']}"
            referencias.append(ref)

    informar(60, 'Organizando as quatro abas…')
    wb = Workbook()
    wb.remove(wb.active)
    total_linhas = max(1, len(registros) + len(referencias))
    escritas = 0

    def aba(nome, colunas, linhas):
        nonlocal escritas
        ws = wb.create_sheet(nome)
        ws.append(colunas)
        for numero_linha, linha in enumerate(linhas, 2):
            _verificar(cancelar)
            valores = [linha.get(k, '') for k in colunas]
            for valor in valores:
                if isinstance(valor, str) and len(valor) > 32767:
                    raise ValueError(f'{nome}: texto maior que 32.767 caracteres. XLSX não comporta esse campo; nenhum dado foi truncado.')
            ws.append(valores)
            # Fontes TXT são dados literais; não executar fórmulas recebidas.
            for cell in ws[numero_linha]:
                if cell.data_type == 'f':
                    cell.data_type = 's'
                cell.alignment = Alignment(vertical='top', wrap_text=True)
            escritas += 1
            if escritas % 25 == 0:
                informar(min(90, 60 + 30 * escritas / total_linhas), f'Gravando linhas: {escritas}/{total_linhas}')
        ws.freeze_panes = 'C2' if nome in ('Base_unificada', 'Referencias_citadas') else 'A2'
        ws.auto_filter.ref = ws.dimensions
        for cell in ws[1]:
            cell.font = Font(bold=True, color='FFFFFF')
            cell.fill = PatternFill('solid', fgColor='163A50')
            cell.alignment = Alignment(wrap_text=True, vertical='center')
        ws.row_dimensions[1].height = 34
        for j, chave in enumerate(colunas, 1):
            ws.column_dimensions[get_column_letter(j)].width = 60 if chave in ('TITULO', 'DESCRICAO', 'REGRAS', 'REFERENCIA_COMPLETA_ORIGINAL') else 45 if any(x in chave for x in ('RESUMO', 'CODIGO', 'OBSERVACOES')) else 25
        return ws

    def colunas(padrao, linhas):
        resultado = list(padrao)
        for linha in linhas:
            for chave in linha:
                if chave not in resultado:
                    resultado.append(chave)
        return resultado

    aba('Base_unificada', colunas(COLUNAS_BASE, registros), registros)
    aba('Referencias_citadas', colunas(COLUNAS_REF, referencias), referencias)
    dicionario = [dict(zip(('VARIAVEL', 'COLUNA', 'MODALIDADES', 'REGRAS', 'ORIGEM', 'EXEMPLO'), r)) for r in DICIONARIO]
    aba('Dicionario_IRAMUTEQ', ['VARIAVEL', 'COLUNA', 'MODALIDADES', 'REGRAS', 'ORIGEM', 'EXEMPLO'], dicionario)
    ndup = sum(r['COPIA_IRAMUTEQ'] == 'duplicada' for r in registros)
    nres = sum(r['RESUMO_IRAMUTEQ'] == 'disp' and r['COPIA_IRAMUTEQ'] == 'original' for r in registros)
    metodo = [
        ('Conteúdo', f'{len(registros)} arquivos; {len(referencias)} referências; {ndup} cópias idênticas; {nres} resumos de registros sem duplicata idêntica.'),
        ('Origem', 'Dados extraídos somente dos TXT selecionados ou contidos nos ZIP. Nenhuma consulta externa ou conferência com PDFs.'),
        ('Duplicatas', 'SHA-256 dos bytes. Cópias idênticas são preservadas e sinalizadas. IDs repetidos com conteúdo diferente recebem sufixo copiaN, sem classificação como duplicata idêntica.'),
        ('Cabeçalhos', 'Dez variáveis em ordem fixa, gravadas como texto pronto para copiar. Alterações manuais das modalidades não recalculam os cabeçalhos; reconverta os TXT para atualizar.'),
        ('Corpus de resumos', 'Filtre COPIA_IRAMUTEQ = original e RESUMO_IRAMUTEQ = disp. Copie BLOCO_RESUMO_IRAMUTEQ para TXT UTF-8. O resumo fornecido pelo NotebookLM não substitui a conferência com a fonte.'),
        ('Preparação textual', 'Somente asteriscos internos e espaços/quebras/tabulações são normalizados. Nenhum resumo ausente é criado.'),
        ('Menções', 'menc = menção textual; nm = não mencionado nos campos analisados. Não representa inclusão/exclusão ou ausência do fenômeno.'),
        ('Campos de menção', ', '.join(SUBSTANTIVOS)),
        ('Campos e referências', 'Aliases padronizados em AJUSTES_CAMPOS. Campos desconhecidos acrescentados ao final. Valores repetidos preservados juntos. Referências nunca sobrescrevem os dados do estudo.'),
        ('Contagem de referências', 'Somente itens REFERENCIA_nnn efetivamente listados. Divergências com NUMERO_TOTAL_REFERENCIAS registradas por linha; referências ausentes não são completadas.'),
        ('Rastreabilidade', 'ARQUIVO_ORIGEM preserva o nome do TXT; ORIGEM_ENTRADA e CAMINHO_NO_ZIP distinguem arquivos homônimos.'),
    ]
    aba('Metodologia', ['ITEM', 'DESCRICAO'], [dict(ITEM=k, DESCRICAO=v) for k, v in metodo])
    informar(93, 'Salvando XLSX…')
    destino = Path(destino)
    temporario = None
    try:
        with tempfile.NamedTemporaryFile(prefix='.bibliometria_', suffix='.xlsx', dir=destino.parent, delete=False) as f:
            temporario = Path(f.name)
        wb.save(temporario)
        _verificar(cancelar)
        os.replace(temporario, destino)
    finally:
        wb.close()
        if temporario is not None and temporario.exists():
            temporario.unlink()
    if progresso:
        progresso(100, 'Concluído.')
    return {'registros': len(registros), 'referencias': len(referencias), 'duplicatas': ndup, 'resumos': nres, 'destino': str(destino)}

DICIONARIO = [('id', 'ID_IRAMUTEQ', 'registro001 etc.', 'Identificador do arquivo, sem espaço, acento ou segundo sublinhado. A cópia recebe registro026copia1.', 'ARQUIVO_ORIGEM', '*id_registro001'), ('ano', 'ANO_IRAMUTEQ', 'Ano com quatro dígitos; ni', 'Aceita somente ano isolado e explícito. ni significa não informado ou não inequívoco.', 'ANO_PUBLICACAO', '*ano_2025'), ('tipo', 'TIPO_IRAMUTEQ', 'artigo; evento; tcc; dissertacao; tese; livro; capitulo; resenha; relatorio; ni', 'Agrupa variações de nomenclatura. Artigo de evento recebe evento. Capítulo descrito como resenha recebe capitulo. Relatório técnico de TCC recebe relatorio.', 'TIPO_DOCUMENTO', '*tipo_artigo'), ('abordagem', 'ABORDAGEM_IRAMUTEQ', 'quali; quanti; mista; ni', 'Mista quando o campo informa mista, métodos mistos ou qualitativa e quantitativa. Apoio estatístico/lexical isolado não transforma qualitativa em mista.', 'ABORDAGEM', '*abordagem_quali'), ('idioma', 'IDIOMA_IRAMUTEQ', 'pt; en; es; fr; ni', 'Idioma principal informado: pt = português, en = inglês, es = espanhol, fr = francês, ni = não informado. Abstract em outro idioma não altera o idioma principal.', 'IDIOMA', '*idioma_pt'), ('redpill', 'REDPILL_IRAMUTEQ', 'menc; nm', 'menc: termo Red Pill/redpill/red-pill presente nos campos substantivos. nm: não mencionado nesses campos. Não representa decisão de elegibilidade.', 'Campos substantivos definidos na aba Metodologia', '*redpill_menc'), ('incel', 'INCEL_IRAMUTEQ', 'menc; nm', 'menc: termo incel/incels presente nos campos substantivos. nm: não mencionado nesses campos. Não representa decisão de elegibilidade.', 'Campos substantivos definidos na aba Metodologia', '*incel_menc'), ('machosfera', 'MACHOSFERA_IRAMUTEQ', 'menc; nm', 'menc: machosfera/manosfera/manosphere presente nos campos substantivos. nm: não mencionado nesses campos. Não representa decisão de elegibilidade.', 'Campos substantivos definidos na aba Metodologia', '*machosfera_menc'), ('resumo', 'RESUMO_IRAMUTEQ', 'disp; ni', 'disp: campo RESUMO_ORIGINAL disponível no TXT. ni: indisponível. Não atesta conferência com PDF.', 'RESUMO_ORIGINAL', '*resumo_disp'), ('copia', 'COPIA_IRAMUTEQ', 'original; duplicada', 'duplicada identifica a cópia de conteúdo idêntico por SHA-256. original indica primeira ocorrência ou arquivo sem duplicata idêntica.', 'SHA256 e DUPLICADO_DE', '*copia_original'), ('ref', 'REFERENCIA_ID', '001 etc.', 'Somente na aba de referências: número da referência dentro do arquivo de origem.', 'REFERENCIA_nnn do TXT', '*ref_001'), ('anoref', 'ANO_REFERENCIA_IRAMUTEQ', 'Ano com quatro dígitos; ni', 'Somente na aba de referências: ano informado na referência citada, distinto do ano do estudo.', 'ANO na referência citada', '*anoref_2020')]
