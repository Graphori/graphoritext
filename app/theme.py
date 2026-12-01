"""Temas da interface, na identidade visual da Graphori (a mesma do GraphoriStat e do GraphoriDraw):
interface em branco e cinzas, navegação clara com o item ativo marcado por uma borda escura, botões
principais escuros; cor só no logo, nos fantasminhas e nos dados. Há também um tema escuro e um perfil
de alto contraste/baixa visão."""
DEFAULT_THEME = 'Claro'
THEMES = {
    'Claro': dict(mode='light', bg='#FFFFFF', panel='#FFFFFF', alt='#FAFAFB', panel2='#F1F2F4', text='#1F2328', muted='#5F6670',
                  faint='#9AA0A8', nav='#F7F7F8', nav_text='#1F2328', nav_sel='#F1F2F4', nav_mark='#2B2F36',
                  ink='#2B2F36', ink_hover='#454B55', ink_text='#FFFFFF', accent='#4889DF', link='#2B2F36',
                  border='#E4E5E8', strong='#CFD2D7', header='#F1F2F4', sel='#E3E9F2',
                  guide='#F7F7F8', guide_mark='#EEB143', warn_bg='#FFF8EC', warn_text='#3A2C0A', warn_border='#F2DFB8',
                  ok_bg='#EAF6EA', ok_text='#1E5A23', toolbar='#F1F2F4', tool_hover='#E4E5E8', tool_on='#DDE3EB',
                  warn='#8A5A00', danger='#B42318', ok='#2E7D32', font=13),
    'Escuro': dict(mode='dark', bg='#17191C', panel='#1E2125', alt='#22262B', panel2='#262A2F', text='#E8EAED', muted='#AAB0B8',
                   faint='#7D848C', nav='#1E2125', nav_text='#E8EAED', nav_sel='#262A2F', nav_mark='#E8EAED',
                   ink='#E8EAED', ink_hover='#C9CDD3', ink_text='#17191C', accent='#6FA3EC', link='#E8EAED',
                   border='#2E3237', strong='#3D4248', header='#262A2F', sel='#2A3446',
                   guide='#1E2125', guide_mark='#EEB143', warn_bg='#2A2416', warn_text='#F2E3C0', warn_border='#4A3D1C',
                   ok_bg='#1D2A1F', ok_text='#A8DDB0', toolbar='#262A2F', tool_hover='#2E3237', tool_on='#34404F',
                   warn='#E8B84D', danger='#FF6B6B', ok='#5CCB75', font=13),
    'Alto contraste / baixa visão': dict(mode='dark', bg='#000000', panel='#0A0A0A', alt='#141414', panel2='#1A1A1A', text='#FFFFFF',
                                         muted='#E0E0E0', faint='#E0E0E0', nav='#000000', nav_text='#FFFFFF', nav_sel='#3A3000',
                                         nav_mark='#FFD43B', ink='#FFD43B', ink_hover='#FFE47A', ink_text='#000000', accent='#FFD43B',
                                         link='#FFD43B', border='#FFFFFF', strong='#FFFFFF', header='#1A1A1A', sel='#5A4A00',
                                         guide='#0A0A0A', guide_mark='#FFD43B', warn_bg='#2A2200', warn_text='#FFFFFF', warn_border='#FFD43B',
                                         ok_bg='#0F2A14', ok_text='#FFFFFF', toolbar='#1A1A1A', tool_hover='#333333', tool_on='#5A4A00',
                                         warn='#FFD43B', danger='#FF8A8A', ok='#7BE196', font=16),
}


def theme_name(name):
    return name if name in THEMES else DEFAULT_THEME


def stylesheet(name):
    t = THEMES[theme_name(name)]
    return f"""
QWidget {{ font-family: 'Segoe UI', 'Noto Sans', sans-serif; font-size:{t['font']}px; color:{t['text']}; }}
QMainWindow, QDialog, QStackedWidget {{ background:{t['bg']}; }}
QToolButton#SpaceToggle {{ padding:5px 10px; border:1px solid {t['strong']}; border-radius:6px; background:{t['panel2']}; }}
QToolButton#SpaceToggle:checked {{ background:{t['ink']}; color:{t['ink_text']}; border-color:{t['ink']}; }}
QScrollArea {{ background:{t['panel']}; border:0; }}
QScrollArea > QWidget > QWidget {{ background:{t['panel']}; }}
QToolBar {{ background:{t['toolbar']}; border:0; border-bottom:1px solid {t['border']}; spacing:2px; padding:2px; }}
QToolBar QToolButton {{ color:{t['text']}; padding:3px; border-radius:5px; }}
QToolBar QToolButton:hover {{ background:{t['tool_hover']}; }}
QToolBar QToolButton:checked {{ background:{t['tool_on']}; }}
QToolBar QLabel#Badge {{ background:{t['tool_hover']}; color:{t['text']}; }}
QDockWidget::title {{ background:{t['header']}; padding:4px 6px; }}
QFrame#Card {{ background:{t['panel']}; border:1px solid {t['border']}; border-radius:8px; }}
QFrame#Header {{ background:{t['bg']}; border-bottom:1px solid {t['border']}; }}
QLabel#H1 {{ font-size:{t['font']+9}px; font-weight:600; color:{t['text']}; }}
QLabel#H2 {{ font-size:{t['font']+3}px; font-weight:600; color:{t['text']}; }}
QLabel#Muted {{ color:{t['muted']}; }}
QLabel#Badge {{ border-radius:9px; padding:2px 9px; background:{t['panel2']}; color:{t['muted']}; border:1px solid {t['border']}; }}
QLabel#BadgeOk {{ border-radius:9px; padding:2px 9px; background:{t['ok_bg']}; color:{t['ok_text']}; border:1px solid {t['border']}; }}
QLabel#BadgeWarn, QPushButton#BadgeWarn {{ border-radius:9px; padding:2px 9px; background:{t['warn_bg']}; color:{t['warn_text']}; border:1px solid {t['warn_border']}; }}
QPushButton#BadgeWarn:hover {{ border:2px solid {t['warn_text']}; padding:1px 8px; }}
QWidget#NavPanel {{ background:{t['nav']}; border-right:1px solid {t['border']}; }}
QTreeWidget#Nav {{ background:{t['nav']}; color:{t['nav_text']}; border:0; padding:6px 0; font-size:{t['font']}px; outline:0; }}
QTreeWidget#Nav::item {{ padding:5px 6px; border:0; border-left:3px solid transparent; }}
QTreeWidget#Nav::item:hover {{ background:{t['nav_sel']}; }}
QTreeWidget#Nav::item:selected {{ background:{t['nav_sel']}; color:{t['nav_text']}; border-left:3px solid {t['nav_mark']}; font-weight:600; }}
QPushButton {{ padding:6px 12px; border:1px solid {t['strong']}; border-radius:6px; background:{t['panel2']}; color:{t['text']}; }}
QPushButton:hover {{ background:{t['tool_hover']}; }}
QPushButton:focus {{ border:2px solid {t['accent']}; padding:5px 11px; }}   /* 2px ring, 1px less padding: the button keeps its size */
QPushButton:pressed {{ background:{t['alt']}; }}
QPushButton:disabled {{ color:{t['faint']}; background:{t['alt']}; border-color:{t['border']}; }}
QPushButton#Primary {{ background:{t['ink']}; color:{t['ink_text']}; border:1px solid {t['ink']}; font-weight:600; }}
QPushButton#Primary:hover {{ background:{t['ink_hover']}; border-color:{t['ink_hover']}; }}
QPushButton#Primary:pressed {{ background:{t['ink_hover']}; border-color:{t['ink_hover']}; padding-top:7px; padding-bottom:5px; }}
QPushButton#Choice {{ text-align:left; padding:12px; border-radius:8px; background:{t['panel']}; border:1px solid {t['border']}; }}
QPushButton#Choice:hover {{ background:{t['alt']}; border-color:{t['strong']}; }}
QPushButton#Choice:pressed {{ background:{t['tool_hover']}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit {{ background:{t['panel']}; border:1px solid {t['strong']}; border-radius:6px; padding:4px 6px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus, QPlainTextEdit:focus {{ border:2px solid {t['accent']}; padding:3px 5px; }}
QTableView, QListWidget, QTreeWidget {{ background:{t['panel']}; alternate-background-color:{t['alt']}; gridline-color:{t['border']}; selection-background-color:{t['sel']}; selection-color:{t['text']}; border:1px solid {t['border']}; border-radius:6px; }}
QHeaderView::section {{ background:{t['header']}; color:{t['muted']}; padding:7px; border:0; border-right:1px solid {t['border']}; border-bottom:1px solid {t['strong']}; font-weight:600; }}
QTabWidget::pane {{ border:1px solid {t['border']}; border-radius:6px; background:{t['panel']}; }}
QTabBar::tab {{ padding:7px 14px; background:transparent; color:{t['muted']}; border-bottom:2px solid transparent; margin-right:4px; }}
QTabBar::tab:selected {{ color:{t['text']}; border-bottom:2px solid {t['nav_mark']}; font-weight:600; }}
QTabBar::tab:hover {{ color:{t['text']}; }}
QProgressBar {{ border:1px solid {t['border']}; border-radius:4px; text-align:center; background:{t['panel2']}; max-height:16px; }}
QProgressBar::chunk {{ background:{t['accent']}; border-radius:3px; }}
QStatusBar {{ background:{t['bg']}; border-top:1px solid {t['border']}; color:{t['muted']}; }}
QSplitter::handle {{ background:{t['border']}; }}
QMenuBar {{ background:{t['bg']}; color:{t['text']}; }}
QMenuBar::item:selected, QMenu::item:selected {{ background:{t['panel2']}; color:{t['text']}; }}
QMenu {{ background:{t['panel']}; color:{t['text']}; border:1px solid {t['border']}; }}
QCheckBox, QRadioButton {{ spacing:6px; }}
QFrame#Guide {{ background:{t['guide']}; border:1px solid {t['border']}; border-left:3px solid {t['guide_mark']}; border-radius:6px; }}
QFrame#Guide QLabel {{ background:transparent; }}
QPushButton#Link {{ border:0; background:transparent; padding:0 4px; color:{t['link']}; text-decoration:underline; }}
QPushButton#Link:hover {{ color:{t['muted']}; }}
QToolTip {{ background:{t['panel']}; color:{t['text']}; border:1px solid {t['strong']}; }}
"""


def colors(name):
    return THEMES[theme_name(name)]
