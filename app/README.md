# GraphoriText 0.9.2

Local desktop app for textual research, in Portuguese: import the material, prepare the corpus (compound terms, writing errors, stopwords), explore it, run IRaMuTeQ-style analyses and edit publication-ready vector graphs, all in one project file. Written in Python (PySide6). A Graphori project; projects saved by older versions still open.

## Run it

- **Windows, no Python:** install the `GraphoriText-<version>-setup.exe` from the `release/` folder of the project. It installs for the current user, without administrator rights, with a desktop shortcut.
- **Windows, from the code:** double-click `run_graphoritext.bat`. The first run creates `.venv` and installs `requirements.txt`.
- **Linux/macOS, from the code:** `sh run_graphoritext.sh` (needs a desktop session).

**Requirements:** Python 3.10 to 3.13 and the packages in `requirements.txt` (PySide6 6.8.3, openpyxl, pymupdf, numpy). Optional local OCR of scanned PDFs: `requirements-ocr.txt`.

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt      # Linux/macOS: .venv/bin/python
.venv/Scripts/python app.py
```

**Build the Windows executable and installer:** `gerar_exe_windows.bat` (PyInstaller with `graphoritext.spec`; compiles `instalador.iss` too if Inno Setup 6 is installed). Use a clean environment with only these requirements.

## What it does

| Stage | What you do |
|---|---|
| Import | raw documents (DOCX, TXT, PDF with optional OCR), a consolidated file, a table (XLSX/CSV), an IRaMuTeQ corpus, or an external graph (SVG/PNG). The corpus language is required. |
| Prepare | join compound terms (`pessoa com deficiência` → `pessoa_com_deficiência`), review possible writing errors and variants, then mark stopwords, in this order. Every table can be exported, edited outside and imported back with a preview and undo. |
| Explore | vocabulary, concordance (keyword in context), general statistics. |
| Analyse | text statistics and Zipf, frequencies, word cloud, similitude (co-occurrence graph), Reinert's descending hierarchical classification (CHD) with its correspondence analysis (AFC), specificities (Lafon) and AFC by variable. Every run keeps the corpus revision, the selected words and the parameters. |
| Results | exportable tables, including profiles with χ² and p, specificities per modality with p, and AFC coordinates with contributions and cos². |
| Graphs | more than ten style templates (Nature, Science, Lancet, NEJM, minimalist, dark, IRaMuTeQ classic…), every colour editable. 7 dendrogram layouts, 6 similitude edge shapes with adjustable curvature, tight halo behind words. Edits happen in a separate editor window organised like Inkscape/BioRender, with tools, docked panels and layers. Exports SVG, PNG and PDF. |
| Record | automatic log, methodological decisions, corpus revisions, TXT report. |

Editing a graph never changes the numbers of the analysis.

## Documentation

- `docs/Manual_GraphoriText.pdf`: full user manual in Portuguese (72 pages, illustrated tutorial).
- `docs/MANUAL.md`: the same content in short form; `CHANGELOG.md`: changes by version.
- `docs/LICENCAS.md`: third-party licences (read before redistributing the executable).
- `examples/`: `exemplo.graphoritext` (a sample project) and `corpus_tutorial/` (the fictitious corpus used in the manual, in every input format).

## Tests

```
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests     # or: sh run_tests.sh
```

70 tests (engines, full flows through the main window, the graph editor). No screen needed. A built executable checks itself with `GraphoriText.exe --autoteste <folder>`.

## Folder layout

```
app.py, page_*.py, ui_common.py, tables.py, sheet_*.py, theme.py, guide.py   main window and screens
core.py                project file, revisions, saving, import/export of tables
ingest.py              input of material (PDF/DOCX/TXT/XLSX/CSV, OCR)
preparation.py, normalization.py, stopwords.py, table_import.py              corpus preparation
analysis.py, lexical.py, iramuteq.py                                         analyses and IRaMuTeQ export
graphics.py, chart_styles.py, chart_more.py                                  vector graphs and style templates
editor.py, editor_window.py, style_dialog.py                                 graph editor (engine, window, style panel)
engines.py, jobs.py    background work (thread or separate process), progress, cancel
notebooklm.py, fichas*.py                                                    optional file-based NotebookLM integration
assets/                logo, watermark, stopword list
docs/, examples/, tests/
```

## Licence

GPL v2 (`LICENSE`). See `docs/LICENCAS.md` for PyMuPDF (AGPL-3.0) and PySide6 (LGPL-3.0).

---

## Em português

Programa desktop, em português, para pesquisa com textos. Ele prepara o corpus, faz análises como as do IRaMuTeQ e gera gráficos editáveis. No Windows, use `run_graphoritext.bat` ou o instalador. O manual completo está em `docs/Manual_GraphoriText.pdf`.
