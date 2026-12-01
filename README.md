<p align="center">
  <a href="https://github.com/Graphori/graphoritext">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="app/assets/logo_completa_branca.png">
      <img src="app/assets/logo_completa.png" alt="GraphoriText" width="440">
    </picture>
  </a>
</p>

<p align="center">
  <b>A free desktop app for textual research.</b><br>
  Prepare a corpus, run IRaMuTeQ-style lexical analyses and turn the results into publication-ready figures, all in one project file.<br>
  No account, no internet connection, no paid plan.
</p>

<p align="center">
  <a href="https://github.com/Graphori/graphoritext/releases/latest"><b>Download for Windows</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/Graphori/graphoritext/releases/latest">User manual (PDF)</a>
  &nbsp;·&nbsp;
  <a href="#em-português">Em português</a>
</p>

<p align="center">
  <img alt="Status: beta" src="https://img.shields.io/badge/status-beta-EEB143">
  <a href="LICENSE"><img alt="License: GPL v2" src="https://img.shields.io/badge/license-GPL%20v2-3E9A3E"></a>
  <img alt="Platform: Windows" src="https://img.shields.io/badge/platform-Windows-4889DF">
  <img alt="Price: free" src="https://img.shields.io/badge/price-free-E13C88">
</p>

<p align="center">
  <img src="docs/editor.png" alt="The GraphoriText chart editor: a similitude graph on the page, the drawing tools on the left and the Style panel with ready-made templates on the right." width="900">
</p>

GraphoriText is a desktop program for the analysis of textual corpora in the tradition of IRaMuTeQ and the Reinert method. It covers the whole path of a study: importing the material, preparing the corpus, exploring it, running the analyses and editing the figures. Every decision is logged in the project, so the analysis can be reported and repeated. The interface is in Portuguese.

## Quick start

1. Download `GraphoriText-<version>-setup.exe` from the [latest release](https://github.com/Graphori/graphoritext/releases/latest) and run it. It installs for your user only (no administrator rights) and adds a desktop shortcut.
2. Import your texts (documents, a table or an IRaMuTeQ corpus) and follow the steps on the left: prepare, explore, analyse, present.
3. Open a chart, adjust it in the editor and export it as SVG, PDF or PNG.

The [user manual](https://github.com/Graphori/graphoritext/releases/latest) explains each step with screenshots. To run from the source code (Windows, Linux or macOS, Python 3.10 to 3.13), see [app/README.md](app/README.md).

## What you can do

- **Import.** Text, PDF (with optional local OCR for scanned pages), spreadsheets and IRaMuTeQ corpora, with variables for each text.
- **Prepare the corpus.** Find and join compound terms, mark writing errors and variants, choose stopwords, and optionally keep numbers as words. Each decision is reviewable and can be undone.
- **Explore.** Vocabulary, concordance (keyword in context) and general statistics.
- **Analyse.** Word frequencies and clouds, similitude (co-occurrence) networks, Descending Hierarchical Classification (Reinert method) with chi-square profiles, specificities and correspondence analysis with p-values for words, word groups and modalities, Zipf distribution, and the **lexical orbit**: a node-based collocation analysis (log-likelihood G² with Bonferroni correction) around a word or group of words you choose.
- **Make figures.** Many ready-made styles (Nature, Science, accessible palettes, dark backgrounds) and layouts (seven dendrogram types, orbit layouts such as galaxy or petals). A vector editor in its own window lets you move, resize, rotate, recolor and rewrite any element, Inkscape-style. Changing the drawing never changes the numbers.
- **Report.** Export tables to CSV or XLSX, export the corpus back to IRaMuTeQ, and keep logs of processes, methodological decisions and corpus revisions.
- **Keep your data on your computer.** Nothing is uploaded; projects are single files that you save where you want.

<p align="center">
  <img src="docs/results.png" alt="The Results screen: the list of analysis runs and the specificities table by modality." width="440">
  <img src="docs/lexical_orbit.png" alt="A lexical orbit drawn in the galaxy layout: the chosen node in the centre and the associated words around it." width="440">
</p>

## How to cite

> PEREIRA, Vinícius Araújo; JORDÃO, Pedro Henrique Fogaça. **GraphoriText**: programa de computador para preparação e análise lexical de corpus textual. Versão 0.9.12. [*S. l.*]: Graphori, 2026. Disponível em: https://github.com/Graphori/graphoritext. Acesso em: [date].

Please mention the version you used. Each version is kept in [Releases](https://github.com/Graphori/graphoritext/releases).

## Suggestions and bugs

[Open an issue](https://github.com/Graphori/graphoritext/issues) and tell us what happened, in which version and, if possible, how to repeat it.

## License

- **The code:** [GNU GPL v2](LICENSE). Notes on the third-party libraries used by the program are in [app/docs/LICENCAS.md](app/docs/LICENCAS.md).
- The Graphori and GraphoriText names and logos and the four ghost mascots are not covered by this license.

## Part of Graphori

GraphoriText is made by [Graphori](https://graphori.org), an independent, non-profit, open data-science initiative for research. Its sibling projects are [GraphoriDraw](https://github.com/Graphori/graphoridraw), a free figure editor for science, and [GraphoriStat](https://github.com/Graphori/graphoristat), a free statistics app written in R. Follow us on Instagram at [@graphori_org](https://www.instagram.com/graphori_org/).

---

## Em português

O **GraphoriText** é um programa gratuito de computador para pesquisa com textos, na tradição do IRaMuTeQ e do método de Reinert. Ele reúne num só arquivo de projeto a importação do material, a preparação do corpus (termos compostos, erros de redação, stopwords), a exploração (vocabulário e concordância), as análises (frequências, nuvem, similitude, CHD, especificidades e AFC com valores de p, Zipf e órbita lexical) e um editor de gráficos vetoriais para figuras de publicação. Tudo fica no seu computador.

- **Baixar para Windows e manual em PDF:** [última versão](https://github.com/Graphori/graphoritext/releases/latest).
- **Erros e sugestões:** [abra uma issue](https://github.com/Graphori/graphoritext/issues).
- **Como citar:** veja a referência em [How to cite](#how-to-cite).

O código está sob a licença [GNU GPL v2](LICENSE). O GraphoriText faz parte da [Graphori](https://graphori.org), uma iniciativa independente e sem fins lucrativos de ciência de dados aberta.
