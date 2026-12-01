"""Fichas documentais (NotebookLM) e enumeração de PDFs.

Organização no GraphoriText:
- a extração de PDF foi para ingest.py; a linha IRaMuTeQ para iramuteq.py;
- acrescentado join_fichas(), que vincula campos escolhidos às linhas do corpus
  pelo ID, com relatório explícito de correspondências e ausências.

Princípios: a ficha TXT é metadado, nunca o corpus; o ID é a
chave de ligação; nada é enviado a serviços externos pelo programa.
"""

from __future__ import annotations

import re
import shutil
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

NA_VALUES = {"", "nao informado", "não informado", "sem_info", "sem info", "n/a", "na", "none", "null"}

# Campos bons candidatos a variáveis documentais. Outros campos continuam preservados
# em metadata_documental para análise bibliométrica, mas não entram automaticamente.
CAMPOS_VARIAVEIS_PADRAO = [
    "ANO_PUBLICACAO", "IDIOMA", "TIPO_DOCUMENTO", "PAIS_ESTUDO",
    "ABORDAGEM", "TIPO_ESTUDO",
]
CAMPOS_CANDIDATOS_VARIAVEIS = [
    *CAMPOS_VARIAVEIS_PADRAO, "DESENHO_METODOLOGICO", "POPULACAO",
    "TEMAS_CENTRAIS", "PERIODICO_OU_OBRA", "LOCAL_ESTUDO",
]

@dataclass
class FichaNotebook:
    id_documento: str
    arquivo: str
    campos: dict[str, str] = field(default_factory=dict)
    linha_sugerida: str = ""
    aviso_id: str = ""


def _ascii(valor: object) -> str:
    return unicodedata.normalize("NFKD", str(valor)).encode("ascii", "ignore").decode()


def normalizar_modalidade(valor: object, limite: int = 80) -> str:
    texto = _ascii(valor).lower().strip()
    texto = re.sub(r"[\r\n\t]+", " ", texto)
    texto = re.sub(r"[^a-z0-9]+", "_", texto).strip("_")
    texto = re.sub(r"_+", "_", texto)
    return texto[:limite].rstrip("_")


def valor_ausente(valor: object) -> bool:
    return normalizar_modalidade(valor, 200).replace("_", " ") in NA_VALUES


def extrair_id_nome(nome: str) -> str:
    stem = Path(nome).stem
    # registro_001, 001, artigo-001, ID_001 etc.
    m = re.search(r"(?i)(?:^|[_\-\s])(?:id[_\-\s]*)?(\d{1,8})(?:$|[_\-\s])", stem)
    if m:
        return m.group(1).zfill(max(3, len(m.group(1))))
    m = re.search(r"(?i)\b([a-z]{1,8}\d{1,8})\b", stem)
    return m.group(1).upper() if m else normalizar_modalidade(stem).upper()


def planejar_enumeracao(caminhos: Iterable[str | Path], inicio: int = 1, largura: int = 3) -> list[tuple[Path, str, str]]:
    arquivos = sorted((Path(p) for p in caminhos), key=lambda p: p.name.casefold())
    return [(p, f"{i:0{largura}d}", f"{i:0{largura}d}.pdf") for i, p in enumerate(arquivos, inicio)]


def enumerar_pdfs(
    caminhos: Iterable[str | Path], destino: str | Path, inicio: int = 1,
    largura: int = 3, copiar: bool = True,
) -> list[dict[str, str]]:
    """Copia (padrão) ou renomeia PDFs, sem sobrescrever, e devolve o mapa de IDs."""
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    plano = planejar_enumeracao(caminhos, inicio, largura)
    saida: list[dict[str, str]] = []
    for origem, ident, novo_nome in plano:
        if origem.suffix.lower() != ".pdf":
            continue
        alvo = destino / novo_nome
        if alvo.exists() and alvo.resolve() != origem.resolve():
            raise FileExistsError(f"Já existe {alvo.name} em {destino}. Nada foi sobrescrito.")
        if copiar:
            if origem.resolve() != alvo.resolve():
                shutil.copy2(origem, alvo)
        else:
            if origem.resolve() != alvo.resolve():
                origem.rename(alvo)
        saida.append({"id": ident, "nome_original": origem.name, "nome_padronizado": novo_nome, "caminho": str(alvo)})
    return saida



def parse_txt_notebook(caminho: str | Path) -> FichaNotebook:
    caminho = Path(caminho)
    texto = caminho.read_text(encoding="utf-8-sig", errors="replace")
    campos: dict[str, str] = {}
    atual: str | None = None
    buffer: list[str] = []

    def fechar() -> None:
        nonlocal atual, buffer
        if atual:
            valor = "\n".join(buffer).strip()
            campos[atual] = valor
        atual, buffer = None, []

    for linha in texto.splitlines():
        limpa = linha.strip()
        # ignora cabeçalhos de seção, marcadores e blocos REFERENCIA_### como campo analítico geral
        if re.fullmatch(r"\[[^\]]+\]", limpa) or limpa.startswith("==="):
            fechar(); continue
        m = re.match(r"^([A-ZÁÀÂÃÉÊÍÓÔÕÚÇ0-9_]+):\s*(.*)$", limpa)
        if m:
            chave = _ascii(m.group(1)).upper()
            # referências individuais ficam preservadas implicitamente no TXT, mas evitamos
            # colidir AUTORES/TITULO de referências com os campos do documento.
            if chave.startswith("REFERENCIA_"):
                fechar(); atual = None; continue
            if chave in {"AUTORES", "ANO", "TITULO", "URL", "DOI", "ISBN", "VOLUME", "NUMERO", "PAGINAS", "EDITORA", "LOCAL", "FONTE_PERIODICO_LIVRO", "REFERENCIA_COMPLETA_ORIGINAL"} and "[REFERÊNCIAS COMPLETAS]" in texto[: texto.find(linha) if linha in texto else 0]:
                # defesa adicional; parser principal já fecha seções
                pass
            fechar(); atual = chave; buffer = [m.group(2)]
        elif atual and limpa:
            buffer.append(limpa)
    fechar()

    # O parser acima pode capturar campos das referências. Reparse até [REFERÊNCIAS COMPLETAS]
    parte_principal = re.split(r"\[REFER[EÊ]NCIAS(?: COMPLETAS)?\]", texto, maxsplit=1, flags=re.I)[0]
    principais: dict[str, str] = {}
    atual = None; buffer = []
    def fechar_principal() -> None:
        nonlocal atual, buffer
        if atual:
            principais[atual] = "\n".join(buffer).strip()
        atual, buffer = None, []
    for linha in parte_principal.splitlines():
        limpa=linha.strip()
        if re.fullmatch(r"\[[^\]]+\]", limpa) or limpa.startswith("==="):
            fechar_principal(); continue
        m=re.match(r"^([A-ZÁÀÂÃÉÊÍÓÔÕÚÇ0-9_]+):\s*(.*)$", limpa)
        if m:
            fechar_principal(); atual=_ascii(m.group(1)).upper(); buffer=[m.group(2)]
        elif atual and limpa:
            buffer.append(limpa)
    fechar_principal()

    # Acrescenta observações finais e contagem/referências resumidas se presentes fora da parte principal.
    for chave in ("INFORMACOES_ADICIONAIS_RELEVANTES", "DADOS_ILEGIVEIS_OU_DUVIDOSOS", "LINHA_IRAMUTEQ", "ID_DOCUMENTO"):
        mm = re.search(rf"(?im)^\s*{re.escape(chave)}\s*:\s*(.+)$", texto)
        if mm:
            principais[chave] = mm.group(1).strip()

    # Compatibilidade entre versões do prompt NotebookLM. Preserva os campos recebidos
    # e também cria chaves canônicas usadas pelo restante do programa.
    aliases = {
        "ANO": "ANO_PUBLICACAO", "ORCID": "ORCID_AUTORES", "AFILIACOES": "AFILIACOES_INSTITUCIONAIS",
        "LOCAL": "LOCAL_PUBLICACAO", "RESUMO": "RESUMO_ORIGINAL", "OBJETIVO": "OBJETIVO_PRINCIPAL",
        "AUTORES_TEORICOS": "AUTORES_TEORICOS_PRINCIPAIS", "DESENHO": "DESENHO_METODOLOGICO",
        "PERIODO": "PERIODO_COLETA", "COLETA_DADOS": "TECNICAS_COLETA",
        "VARIAVEIS_OU_CATEGORIAS": "VARIAVEIS_CATEGORIAS_ANALISADAS", "SOFTWARES": "SOFTWARES_UTILIZADOS",
        "DADOS_QUANTITATIVOS": "DADOS_QUANTITATIVOS_RELEVANTES", "ACHADOS_QUALITATIVOS": "ACHADOS_QUALITATIVOS_RELEVANTES",
        "INFORMACOES_ADICIONAIS": "INFORMACOES_ADICIONAIS_RELEVANTES",
        "DADOS_DUVIDOSOS_OU_ILEGIVEIS": "DADOS_ILEGIVEIS_OU_DUVIDOSOS",
    }
    for origem, destino in aliases.items():
        if origem in principais and destino not in principais:
            principais[destino] = principais[origem]

    id_interno = principais.get("ID_DOCUMENTO", "").strip()
    if id_interno and not valor_ausente(id_interno):
        ident = normalizar_modalidade(id_interno).upper()
        aviso = ""
    else:
        ident = extrair_id_nome(caminho.name)
        aviso = "ID inferido do nome do TXT"
    linha = principais.get("LINHA_IRAMUTEQ", "").strip()
    return FichaNotebook(ident, caminho.name, principais, linha, aviso)


def importar_fichas_notebook(caminhos: Iterable[str | Path]) -> list[FichaNotebook]:
    fichas = [parse_txt_notebook(p) for p in caminhos]
    ids = [f.id_documento for f in fichas]
    duplicados = sorted({i for i in ids if ids.count(i) > 1})
    if duplicados:
        raise ValueError("IDs duplicados nas fichas NotebookLM: " + ", ".join(duplicados))
    return fichas


def variaveis_da_ficha(ficha: FichaNotebook, campos: Iterable[str] | None = None) -> dict[str, str]:
    escolhidos = list(campos or CAMPOS_CANDIDATOS_VARIAVEIS)
    saida: dict[str, str] = {}
    for campo in escolhidos:
        valor = ficha.campos.get(campo, "").strip()
        if valor and not valor_ausente(valor):
            saida[normalizar_modalidade(campo)] = valor
    return saida




def join_fichas(rows, columns, fichas, campos, sobrescrever=False):
    """Acrescenta campos das fichas como variáveis, ligando pelo ID textual exato.

    Não altera linhas sem ficha; não cria linhas para fichas sem texto. Retorna
    (columns, rows, relatorio). Valores existentes só são substituídos quando
    ``sobrescrever`` é verdadeiro — caso contrário a divergência é relatada.
    """
    por_id = {}
    for f in fichas:
        por_id.setdefault(f.id_documento.casefold(), f)
    novas_colunas = list(columns)
    nomes = []
    for campo in campos:
        nome = normalizar_modalidade(campo)
        nomes.append((campo, nome))
        if nome not in novas_colunas:
            novas_colunas.append(nome)
    saida, ligadas, conflitos = [], [], []
    for r in rows:
        r = dict(r)
        f = por_id.get(str(r.get("ID", "")).casefold())
        if f is not None:
            ligadas.append(r.get("ID"))
            for campo, nome in nomes:
                valor = f.campos.get(campo, "").strip()
                if not valor or valor_ausente(valor):
                    continue
                atual = str(r.get(nome, "") or "")
                if atual and atual != valor and not sobrescrever:
                    conflitos.append(f"{r.get('ID')}: {nome} mantém '{atual[:40]}' (ficha: '{valor[:40]}')")
                    continue
                r[nome] = valor
        for _, nome in nomes:
            r.setdefault(nome, "")
        saida.append(r)
    ids_corpus = {str(r.get("ID", "")).casefold() for r in rows}
    sem_texto = sorted(f.id_documento for f in fichas if f.id_documento.casefold() not in ids_corpus)
    sem_ficha = sorted(str(r.get("ID")) for r in rows if str(r.get("ID", "")).casefold() not in por_id)
    relatorio = dict(ligadas=len(ligadas), sem_ficha=sem_ficha, fichas_sem_texto=sem_texto, conflitos=conflitos)
    return novas_colunas, saida, relatorio
