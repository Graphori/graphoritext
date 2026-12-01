# -*- mode: python ; coding: utf-8 -*-
# Build reprodutível do GraphoriText (pasta única, necessária para os processos de cálculo).
from PyInstaller.utils.hooks import collect_data_files
datas = [('assets', 'assets'), ('LICENSE', '.'), ('docs', 'docs')]
import os as _os, PySide6 as _ps
_qm = _os.path.join(_os.path.dirname(_ps.__file__), 'translations', 'qtbase_pt_BR.qm')
if _os.path.exists(_qm):
    datas += [(_qm, 'PySide6/translations')]  # botões padrão do Qt em português
hidden = ['preparation', 'normalization', 'analysis', 'ingest', 'core', 'engines', 'fichas', 'fichas_xlsx', 'iramuteq', 'notebooklm', 'graphics', 'autoteste', 'stopwords', 'numpy', 'chart_styles', 'style_dialog', 'chart_more', 'lexical', 'table_import', 'editor_window', 'page_graficos']
try:
    datas += collect_data_files('rapidocr')
    hidden += ['rapidocr', 'onnxruntime', 'cv2']
except Exception:
    pass
a = Analysis(['app.py'], pathex=['.'], datas=datas, hiddenimports=hidden,
             excludes=['tkinter', 'torch', 'tensorflow', 'paddle', 'openvino', 'scipy', 'pandas', 'matplotlib', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.Qt3DCore',
                       'PySide6.QtQuick', 'PySide6.QtQml', 'PySide6.QtMultimedia', 'IPython', 'pytest'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='GraphoriText', console=False, icon='assets/logo.ico')
coll = COLLECT(exe, a.binaries, a.datas, name='GraphoriText')
