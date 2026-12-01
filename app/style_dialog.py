"""Janela "Estilo e modelo": galeria de modelos prontos, prévia ao vivo e todos os ajustes.

Trocar o modelo ou um parâmetro redesenha o gráfico a partir dos dados da análise; nada muda nos
resultados. Modelos do usuário ficam guardados nas preferências do computador (QSettings) e
servem para qualquer projeto.
"""
import copy
import json

from PySide6.QtCore import Qt, QSize, QTimer, QSettings
from PySide6.QtGui import QColor, QIcon, QPixmap, QFont
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem, QLabel, QTabWidget, QWidget, QFormLayout,
                               QComboBox, QSpinBox, QDoubleSpinBox, QCheckBox, QLineEdit, QFontComboBox, QPushButton, QColorDialog,
                               QScrollArea, QInputDialog, QMessageBox, QSplitter, QGridLayout, QDialogButtonBox, QSizePolicy)

import chart_styles as S
import graphics as G

SETTINGS_KEY = 'graficos/modelos_usuario'


def user_templates():
    raw = QSettings().value(SETTINGS_KEY, '')
    try:
        return json.loads(raw) if raw else {}
    except Exception:
        return {}


def save_user_templates(data):
    QSettings().setValue(SETTINGS_KEY, json.dumps(data, ensure_ascii=False))


def default_template(kind):
    return S.template_name(QSettings().value(f'graficos/padrao_{kind}', S.DEFAULT_TEMPLATE))


def default_style(kind):
    """Estilo para gráficos novos: o modelo marcado como padrão (pronto ou do usuário)."""
    name = default_template(kind); users = user_templates()
    if name not in S.TEMPLATES and name not in users:
        name = S.DEFAULT_TEMPLATE
    return dict(template=name, params=S.style_from_template(name, kind, users))


def thumb_params(kind, params):
    """Versão leve do estilo para miniaturas: sem a etapa de afastar palavras (a mais demorada) e com menos palavras na AFC."""
    params = dict(params)
    if kind in ('afc', 'similitude'):
        params['declutter'] = False
    if kind == 'afc':
        params['afc_words'] = min(int(params.get('afc_words', 20)), 8)
    return params


class ColorButton(QPushButton):
    def __init__(self, allow_none=False, on_change=None, none_text='nenhum / transparente'):
        super().__init__(); self.allow_none = allow_none; self.value = ''; self.on_change = on_change; self.none_text = none_text
        self.setMinimumWidth(110); self.clicked.connect(self.pick)

    def set(self, v):
        self.value = v or ''
        if self.value:
            fg = S._contrast(self.value)
            self.setText(self.value.upper()); self.setStyleSheet(f'background:{self.value}; color:{fg}; border:1px solid #888; padding:3px 8px;')
        else:
            self.setText(self.none_text); self.setStyleSheet('')

    def pick(self):
        c = QColorDialog.getColor(QColor(self.value or '#FFFFFF'), self, 'Escolher cor')
        if c.isValid():
            self.set(c.name().upper()); self.on_change and self.on_change()

    def contextMenuEvent(self, event):
        if self.allow_none:
            self.set(''); self.on_change and self.on_change()


class Swatches(QWidget):
    """Cores da paleta: clique para trocar uma cor; + acrescenta; − remove a última."""
    def __init__(self, on_change):
        super().__init__(); self.on_change = on_change; self.colors = []
        self.grid = QGridLayout(self); self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setSpacing(4); self.grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)

    def set(self, colors):
        self.colors = list(colors or []); self.rebuild()

    def rebuild(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.setParent(None); w.deleteLater()
        for i, c in enumerate(self.colors):
            b = QPushButton(); b.setFixedSize(26, 22); b.setToolTip(f'Cor {i + 1}: {c} (clique para trocar)')
            b.setStyleSheet(f'background:{c}; border:1px solid #777;'); b.clicked.connect(lambda _=False, i=i: self.pick(i))
            self.grid.addWidget(b, i // 6, i % 6)
        n = len(self.colors)
        add = QPushButton('+'); add.setFixedSize(26, 22); add.setStyleSheet('padding:0; font-weight:bold;'); add.setToolTip('Acrescentar cor'); add.clicked.connect(self.add)
        rem = QPushButton('−'); rem.setFixedSize(26, 22); rem.setStyleSheet('padding:0; font-weight:bold;'); rem.setToolTip('Remover a última cor'); rem.clicked.connect(self.remove)
        self.grid.addWidget(add, n // 6, n % 6); self.grid.addWidget(rem, (n + 1) // 6, (n + 1) % 6)

    def pick(self, i):
        c = QColorDialog.getColor(QColor(self.colors[i]), self, f'Cor {i + 1} da paleta')
        if c.isValid():
            self.colors[i] = c.name().upper(); self.rebuild(); self.on_change()

    def add(self):
        c = QColorDialog.getColor(QColor('#888888'), self, 'Nova cor da paleta')
        if c.isValid():
            self.colors.append(c.name().upper()); self.rebuild(); self.on_change()

    def remove(self):
        if len(self.colors) > 1:
            self.colors.pop(); self.rebuild(); self.on_change()


class StyleForm:
    """Formulário de parâmetros de estilo (abas por grupo), comum à janela e ao painel do editor.

    Quem usa define ``kind``, ``params``, ``widgets``, ``loading``, ``tabs`` e o método ``changed``.
    """
    def build_form(self):
        forms = {}
        for group, key, label, typ, opts, _kind in S.params_for(self.kind):
            if group not in forms:
                page = QWidget(); form = QFormLayout(page); form.setLabelAlignment(Qt.AlignRight); form.setRowWrapPolicy(QFormLayout.WrapAllRows if getattr(self, 'form_wrap', False) else QFormLayout.DontWrapRows)
                sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(page); forms[group] = (form, sc)
            form = forms[group][0]
            if typ == 'bool':
                w = QCheckBox(label); w.toggled.connect(self.changed); form.addRow(w)
            else:
                if typ == 'choice':
                    w = QComboBox(); w.addItems(opts); w.currentIndexChanged.connect(self.changed)
                elif typ == 'int':
                    w = QSpinBox(); w.setRange(*opts); w.valueChanged.connect(self.changed)
                elif typ == 'float':
                    w = QDoubleSpinBox(); w.setRange(*opts); w.setSingleStep(0.5); w.setDecimals(1); w.valueChanged.connect(self.changed)
                elif typ == 'text':
                    w = QLineEdit(); w.textChanged.connect(self.changed)
                elif typ == 'font':
                    w = QFontComboBox(); w.currentFontChanged.connect(self.changed)
                elif typ == 'palette':
                    w = QComboBox(); w.addItems(list(G.PALETTES)); w.currentIndexChanged.connect(self.palette_changed)
                elif typ == 'colors':
                    w = Swatches(self.changed)
                else:
                    auto = typ == 'color_or_auto'
                    w = ColorButton(allow_none=typ in ('color_or_none', 'color_or_auto'), on_change=self.changed,
                                    none_text='automático (cor do texto)' if auto else 'nenhum / transparente')
                    if w.allow_none:
                        box = QWidget(); bl = QHBoxLayout(box); bl.setContentsMargins(0, 0, 0, 0); bl.addWidget(w, 1)
                        reset = QPushButton('×'); reset.setFixedWidth(28)
                        reset.setToolTip('Voltar ao automático' if auto else 'Sem cor (transparente)')
                        reset.clicked.connect(lambda _=False, b=w: (b.set(''), self.changed())); bl.addWidget(reset)
                        lab = QLabel(label); lab.setWordWrap(True); form.addRow(lab, box); self.widgets[key] = (w, typ); continue
                lab = QLabel(label); lab.setWordWrap(True); form.addRow(lab, w)
            self.widgets[key] = (w, typ)
        for group in S.GROUPS:
            if group in forms:
                self.tabs.addTab(forms[group][1], group)

    def load_params(self):
        self.loading = True
        for key, (w, typ) in self.widgets.items():
            v = self.params.get(key)
            if typ == 'bool':
                w.setChecked(bool(v))
            elif typ in ('choice', 'palette'):
                i = w.findText(str(v)); w.setCurrentIndex(max(0, i))
            elif typ in ('int', 'float'):
                w.setValue(v)
            elif typ == 'text':
                w.setText(v or '')
            elif typ == 'font':
                w.setCurrentFont(QFont(v))
            elif typ == 'colors':
                w.set(v)
            else:
                w.set(v)
        self.loading = False

    def read_params(self):
        for key, (w, typ) in self.widgets.items():
            if typ == 'bool':
                v = w.isChecked()
            elif typ in ('choice', 'palette'):
                v = w.currentText()
            elif typ in ('int', 'float'):
                v = w.value()
            elif typ == 'text':
                v = w.text()
            elif typ == 'font':
                v = w.currentFont().family()
            elif typ == 'colors':
                v = list(w.colors)
            else:
                v = w.value
            self.params[key] = v

    def palette_changed(self):
        if self.loading:
            return
        name = self.widgets['palette'][0].currentText(); self.widgets['colors'][0].set(G.PALETTES[name]); self.changed()



class StyleDialog(QDialog, StyleForm):
    def __init__(self, parent, kind, analysis, current=None):
        super().__init__(parent); self.kind = kind; self.analysis = analysis; self.users = user_templates()
        self.setWindowTitle(f'Estilo e modelo do gráfico — {S.KINDS.get(kind, kind)}')
        cur = current or default_style(kind)
        self.template = S.template_name(cur.get('template', S.DEFAULT_TEMPLATE)); self.params = S.complete(cur.get('params'), kind)
        self.loading = False; self.widgets = {}
        lay = QVBoxLayout(self)
        intro = QLabel('Escolha um <b>modelo</b> à esquerda e ajuste o que quiser à direita: a prévia muda na hora. '
                       'Os números do gráfico continuam os da análise — só a aparência muda. Depois de aplicar, ainda é possível '
                       'mover e editar cada elemento em <b>Habilitar edição</b>.')
        intro.setWordWrap(True); lay.addWidget(intro)
        split = QSplitter(); lay.addWidget(split, 1)
        # galeria
        left = QWidget(); ll = QVBoxLayout(left); ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QLabel('<b>Modelos</b>'))
        self.gallery = QListWidget(); self.gallery.setViewMode(QListWidget.IconMode); self.gallery.setFlow(QListWidget.TopToBottom)
        self.gallery.setWrapping(False); self.gallery.setMovement(QListWidget.Static); self.gallery.setResizeMode(QListWidget.Adjust)
        self.gallery.setIconSize(QSize(200, 140)); self.gallery.setGridSize(QSize(224, 178)); self.gallery.setWordWrap(True)
        self.gallery.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.gallery.currentItemChanged.connect(self.pick_template); ll.addWidget(self.gallery, 1)
        row = QHBoxLayout(); ll.addLayout(row)
        self.save_btn = QPushButton('Salvar como meu modelo…'); self.save_btn.clicked.connect(self.save_template); row.addWidget(self.save_btn)
        self.del_btn = QPushButton('Excluir'); self.del_btn.setToolTip('Exclui o modelo selecionado (só modelos seus)'); self.del_btn.clicked.connect(self.delete_template)
        row.addWidget(self.del_btn)
        left.setMinimumWidth(250); left.setMaximumWidth(300); split.addWidget(left)
        # prévia
        mid = QWidget(); ml = QVBoxLayout(mid); ml.setContentsMargins(0, 0, 0, 0)
        self.desc = QLabel(); self.desc.setWordWrap(True); self.desc.setObjectName('Muted'); ml.addWidget(self.desc)
        self.preview = QLabel(); self.preview.setAlignment(Qt.AlignCenter); self.preview.setMinimumSize(360, 260)
        self.preview.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored); self.preview.setStyleSheet('background:#E9EEF3; border-radius:6px;')
        ml.addWidget(self.preview, 1); split.addWidget(mid)
        # ajustes
        self.tabs = QTabWidget(); split.addWidget(self.tabs); self.build_form()
        split.setSizes([260, 640, 520]); self.tabs.setMinimumWidth(470); self.tabs.setUsesScrollButtons(False)
        bottom = QHBoxLayout(); lay.addLayout(bottom)
        self.as_default = QCheckBox('Usar este modelo como padrão para novos gráficos deste tipo'); bottom.addWidget(self.as_default)
        bottom.addStretch()
        reset = QPushButton('Desfazer ajustes do modelo'); reset.setToolTip('Volta aos valores originais do modelo selecionado'); reset.clicked.connect(self.reset)
        bottom.addWidget(reset)
        box = QDialogButtonBox(); self.ok = box.addButton('Aplicar ao gráfico', QDialogButtonBox.AcceptRole); box.addButton('Cancelar', QDialogButtonBox.RejectRole)
        self.ok.setObjectName('Primary'); box.accepted.connect(self.accept); box.rejected.connect(self.reject); bottom.addWidget(box)
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(120); self.timer.timeout.connect(self.render_preview)
        from ui_common import fit_window
        fit_window(self, 1380, 860)
        self.fill_gallery(); self.load_params(); self.render_preview()

    # ------------------------------------------------------------ galeria
    def build(self, params):
        return S.build(self.kind, self.analysis, params)

    def thumb(self, params):
        from editor import render_elements
        img = render_elements(self.build(thumb_params(self.kind, params)), 352)
        pm = QPixmap.fromImage(img).scaled(352, 248, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        return QIcon(pm)

    def fill_gallery(self):
        self.gallery.blockSignals(True); self.gallery.clear(); current = None
        sections = [('Modelos prontos', [(n, S.TEMPLATES[n][1], False) for n in S.template_names(self.kind)]),
                    ('Meus modelos', [(n, 'Modelo salvo por você.', True) for n, t in sorted(self.users.items()) if t.get('kind') in (None, self.kind)])]
        for title, items in sections:
            if not items:
                continue
            for name, desc, user in items:
                it = QListWidgetItem(self.thumb(S.style_from_template(name, self.kind, self.users)), ('★ ' if user else '') + name)
                it.setData(Qt.UserRole, name); it.setData(Qt.UserRole + 1, user); it.setToolTip(desc)
                self.gallery.addItem(it)
                if name == self.template:
                    current = it
        self.gallery.blockSignals(False)
        if current:
            self.gallery.setCurrentItem(current)
        self.del_btn.setEnabled(bool(current and current.data(Qt.UserRole + 1)))
        self.as_default.setChecked(default_template(self.kind) == self.template)

    def pick_template(self, item, _prev=None):
        if not item or not item.data(Qt.UserRole):
            return
        self.template = item.data(Qt.UserRole); self.params = S.style_from_template(self.template, self.kind, self.users)
        self.del_btn.setEnabled(bool(item.data(Qt.UserRole + 1)))
        self.as_default.setChecked(default_template(self.kind) == self.template)
        self.load_params(); self.render_preview()

    def reset(self):
        self.params = S.style_from_template(self.template, self.kind, self.users); self.load_params(); self.render_preview()

    def save_template(self):
        name, ok = QInputDialog.getText(self, 'Salvar como meu modelo', 'Nome do modelo (fica disponível em todos os projetos):',
                                        text=f'{self.template} (meu)')
        name = name.strip()
        if not ok or not name:
            return
        if name in S.TEMPLATES:
            QMessageBox.information(self, 'Modelos', 'Esse nome é de um modelo pronto. Escolha outro nome.'); return
        self.users[name] = dict(kind=self.kind, params=copy.deepcopy(self.params)); save_user_templates(self.users)
        self.template = name; self.fill_gallery()

    def delete_template(self):
        it = self.gallery.currentItem()
        if not it or not it.data(Qt.UserRole + 1):
            return
        name = it.data(Qt.UserRole)
        if QMessageBox.question(self, 'Excluir modelo', f'Excluir o modelo "{name}"? Gráficos que já o usam não mudam.') != QMessageBox.Yes:
            return
        self.users.pop(name, None); save_user_templates(self.users)
        if default_template(self.kind) == name:
            QSettings().remove(f'graficos/padrao_{self.kind}')
        self.template = S.DEFAULT_TEMPLATE; self.params = S.style_from_template(self.template, self.kind, self.users)
        self.fill_gallery(); self.load_params(); self.render_preview()

    def changed(self, *_):
        if not self.loading:
            self.timer.start()

    def render_preview(self):
        from editor import render_elements
        self.read_params()
        img = render_elements(self.build(self.params), 1100)
        self.preview_image = img; self.show_preview()
        desc = S.TEMPLATES.get(self.template, (None, 'Modelo salvo por você.', None))[1]
        self.desc.setText(f'<b>{self.template}</b> — {desc}')

    def show_preview(self):
        if getattr(self, 'preview_image', None) is not None:
            pm = QPixmap.fromImage(self.preview_image)
            self.preview.setPixmap(pm.scaled(self.preview.size() - QSize(16, 16), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event); self.show_preview()

    def chosen_style(self):
        self.read_params()
        if self.as_default.isChecked():
            QSettings().setValue(f'graficos/padrao_{self.kind}', self.template)
        return dict(template=self.template, params=copy.deepcopy(self.params))


class StylePanel(QWidget, StyleForm):
    """Painel "Estilo" do editor de gráficos: modelos e ajustes aplicados direto no desenho (sem janela de prévia).

    ``apply(style)`` é chamado (com pequena espera) a cada mudança; o próprio desenho do editor é a prévia.
    """
    form_wrap = True

    def __init__(self, apply):
        super().__init__(); self.apply_fn = apply; self.kind = None; self.analysis = None; self.users = user_templates()
        self.template = S.DEFAULT_TEMPLATE; self.params = {}; self.widgets = {}; self.loading = False; self.thumb_queue = []
        lay = QVBoxLayout(self); lay.setContentsMargins(6, 6, 6, 6)
        self.msg = QLabel(); self.msg.setWordWrap(True); self.msg.setObjectName('Muted'); lay.addWidget(self.msg)
        lay.addWidget(QLabel('<b>Modelos</b> (clique para aplicar)'))
        self.gallery = QListWidget(); self.gallery.setViewMode(QListWidget.IconMode); self.gallery.setMovement(QListWidget.Static)
        self.gallery.setResizeMode(QListWidget.Adjust); self.gallery.setIconSize(QSize(120, 84)); self.gallery.setGridSize(QSize(134, 118))
        self.gallery.setWordWrap(True); self.gallery.setMinimumHeight(130); self.gallery.setMaximumHeight(270)
        self.gallery.itemClicked.connect(self.pick_template); lay.addWidget(self.gallery, 2)
        row = QHBoxLayout(); lay.addLayout(row)
        self.save_btn = QPushButton('Salvar como meu modelo…'); self.save_btn.clicked.connect(self.save_template); row.addWidget(self.save_btn)
        reset = QPushButton('Desfazer ajustes'); reset.setToolTip('Volta aos valores originais do modelo escolhido'); reset.clicked.connect(self.reset)
        row.addWidget(reset)
        self.as_default = QCheckBox('Usar este modelo como padrão para novos gráficos deste tipo'); self.as_default.toggled.connect(self.toggle_default)
        lay.addWidget(self.as_default)
        lay.addWidget(QLabel('<b>Ajustes</b>'))
        self.holder = QVBoxLayout(); lay.addLayout(self.holder, 5); self.tabs = None
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(350); self.timer.timeout.connect(self.emit_style)
        self.thumb_timer = QTimer(self); self.thumb_timer.setInterval(30); self.thumb_timer.timeout.connect(self.next_thumb)
        self.set_chart(None, None, None)

    def set_chart(self, kind, analysis, style):
        """Mostra os modelos e ajustes do gráfico carregado no editor (sem aplicar nada)."""
        self.timer.stop(); self.thumb_timer.stop(); self.kind = kind; self.analysis = analysis
        if self.tabs is not None:
            self.tabs.setParent(None); self.tabs.deleteLater(); self.tabs = None
        self.widgets = {}; self.gallery.clear()
        usable = bool(kind and analysis)
        for w in (self.gallery, self.save_btn, self.as_default):
            w.setEnabled(usable)
        if not usable:
            self.msg.setText('Os modelos e ajustes de estilo valem para gráficos gerados por uma análise do GraphoriText. '
                             'Gráficos importados de outros programas são ajustados camada por camada (painel Propriedades).')
            return
        self.msg.setText('Cada mudança redesenha o gráfico a partir dos dados da análise: os números não mudam.')
        cur = style or default_style(kind)
        self.template = S.template_name(cur.get('template', S.DEFAULT_TEMPLATE)); self.params = S.complete(cur.get('params'), kind)
        self.tabs = QTabWidget(); self.tabs.setUsesScrollButtons(True); self.holder.addWidget(self.tabs); self.build_form()
        self.load_params(); self.fill_gallery()

    def fill_gallery(self):
        """Lista os modelos já; as miniaturas são desenhadas aos poucos, sem travar a janela."""
        self.gallery.clear(); self.thumb_queue = []
        items = [(n, S.TEMPLATES[n][1], False) for n in S.template_names(self.kind)]
        items += [(n, 'Modelo salvo por você.', True) for n, t in sorted(self.users.items()) if t.get('kind') in (None, self.kind)]
        blank = QPixmap(120, 84); blank.fill(QColor('#E9EEF3'))
        for name, desc, user in items:
            it = QListWidgetItem(QIcon(blank), ('★ ' if user else '') + name); it.setData(Qt.UserRole, name); it.setToolTip(desc)
            self.gallery.addItem(it); self.thumb_queue.append(it)
            if name == self.template:
                it.setSelected(True)
        self.as_default.blockSignals(True); self.as_default.setChecked(default_template(self.kind) == self.template); self.as_default.blockSignals(False)
        self.thumb_timer.start()

    def next_thumb(self):
        if not self.thumb_queue:
            self.thumb_timer.stop(); return
        it = self.thumb_queue.pop(0)
        try:
            from editor import render_elements
            st = S.style_from_template(it.data(Qt.UserRole), self.kind, self.users)
            img = render_elements(S.build(self.kind, self.analysis, thumb_params(self.kind, st)), 240)
            it.setIcon(QIcon(QPixmap.fromImage(img).scaled(240, 168, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
        except RuntimeError:  # item removido (outro gráfico carregado)
            pass

    def pick_template(self, item):
        if not item or not item.data(Qt.UserRole) or not self.kind:
            return
        self.template = item.data(Qt.UserRole); self.params = S.style_from_template(self.template, self.kind, self.users)
        self.as_default.blockSignals(True); self.as_default.setChecked(default_template(self.kind) == self.template); self.as_default.blockSignals(False)
        self.load_params(); self.emit_style()

    def reset(self):
        if self.kind:
            self.params = S.style_from_template(self.template, self.kind, self.users); self.load_params(); self.emit_style()

    def toggle_default(self, on):
        if self.kind:
            if on:
                QSettings().setValue(f'graficos/padrao_{self.kind}', self.template)
            elif default_template(self.kind) == self.template:
                QSettings().remove(f'graficos/padrao_{self.kind}')

    def save_template(self):
        if not self.kind:
            return
        name, ok = QInputDialog.getText(self, 'Salvar como meu modelo', 'Nome do modelo (fica disponível em todos os projetos):', text=f'{self.template} (meu)')
        name = name.strip()
        if not ok or not name:
            return
        if name in S.TEMPLATES:
            QMessageBox.information(self, 'Modelos', 'Esse nome é de um modelo pronto. Escolha outro nome.'); return
        self.read_params(); self.users[name] = dict(kind=self.kind, params=copy.deepcopy(self.params)); save_user_templates(self.users)
        self.template = name; self.fill_gallery()

    def changed(self, *_):
        if not self.loading and self.kind:
            self.timer.start()

    def style(self):
        self.read_params(); return dict(template=self.template, params=copy.deepcopy(self.params))

    def emit_style(self):
        self.timer.stop()
        if self.kind:
            self.apply_fn(self.style())
