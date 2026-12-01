# Licenças e dependências

| Componente | Uso no GraphoriText | Licença | Observação |
|---|---|---|---|
| Código do GraphoriText | todo o aplicativo | GNU GPL v2 (arquivo `LICENSE`, recebido com o pacote 0.4.0) | Mantido. |
| Módulos de entrada, normalização, fichas e IRaMuTeQ | `ingest`, `normalization`, `fichas`, `fichas_xlsx`, `notebooklm`, `iramuteq`, partes de `graphics` | GNU GPL v2, como o restante do código | Código da própria equipe. |
| PySide6 6.8.3 (Qt) | interface | LGPL v3 / GPL / comercial | Já usado na 0.4. A FSF considera LGPLv3 incompatível com "GPL v2 **somente**"; ver recomendação abaixo. |
| openpyxl | XLSX | MIT | Compatível. |
| PyMuPDF (fitz) | leitura de PDF | **AGPL-3.0** ou comercial (Artifex) | Distribuir o executável com PyMuPDF implica cumprir a AGPL-3.0 (código-fonte disponível). Também incompatível com "GPL v2 somente". |
| RapidOCR, ONNX Runtime, OpenCV, NumPy | OCR local opcional, reconstrução de PNG | Apache-2.0 / MIT / Apache-2.0 / BSD | Apache-2.0 é compatível com GPLv3, não com GPLv2. |
| Logo GraphoriText | identidade visual | Fornecida pelo usuário | A licença do código não transfere direitos sobre a logo. |

## Recomendação (decisão do autor)
Para redistribuir o executável completo sem conflito, a forma mais simples é relicenciar o código
próprio como **"GPL v2 ou posterior"** (ou GPL v3), o que torna compatíveis LGPLv3, Apache-2.0 e,
na forma combinada, AGPL-3.0. Alternativas: distribuir sem PyMuPDF/OCR (PDF e OCR desativados) ou
obter licença comercial do PyMuPDF. O pacote entregue não altera a licença por conta própria.
Uso local pelo próprio pesquisador não é afetado.
