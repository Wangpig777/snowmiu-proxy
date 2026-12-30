"""Clash Verge Rev style theme (light default, dark optional).

Palette values match the reference app's published default theme
(primary #007AFF, background #F5F5F5, dark background #2E303D) so the
replica looks the same; all QSS here is written for this project.

pyside6_desktop QSS rules applied: inline styles in the UI always carry
an explicit ``color:`` (rule 1) and a widget-type selector so they do
not bleed into children (rules 2/27); scroll areas, combo dropdowns
and table headers are styled explicitly (rules 4/36).
"""
from __future__ import annotations

LIGHT = {
    "bg": "#F5F5F5",
    "sidebar": "#F5F5F5",
    "card": "#FFFFFF",
    "card_hover": "#FAFAFA",
    "border": "#E6E6E6",
    "text": "#000000",
    "text2": "#3C3C43",
    "muted": "#8A8A8E",
    "primary": "#007AFF",
    "primary_soft": "#DCEBFF",
    "primary_chip_bg": "#EAF3FF",
    "secondary": "#FC9B76",
    "success": "#06943D",
    "warning": "#FF9500",
    "error": "#FF3B30",
    "switch_off": "#D8D8DC",
    "input_bg": "#FFFFFF",
    "header_bg": "#F5F5F5",
    "dialog_bg": "#FFFFFF",
    "wallpaper": False,
    "card_radius": 8,
}

DARK = {
    "bg": "#2E303D",
    "sidebar": "#2E303D",
    "card": "#3A3D4D",
    "card_hover": "#41455A",
    "border": "#4A4E63",
    "text": "#FFFFFF",
    "text2": "#EBEBF5",
    "muted": "#9A9DB0",
    "primary": "#0A84FF",
    "primary_soft": "#274B73",
    "primary_chip_bg": "#2C4A6E",
    "secondary": "#FF9F0A",
    "success": "#30D158",
    "warning": "#FF9F0A",
    "error": "#FF453A",
    "switch_off": "#5A5E73",
    "input_bg": "#343746",
    "header_bg": "#2E303D",
    "dialog_bg": "#343746",
    "wallpaper": False,
    "card_radius": 8,
}

# SkillManager winter theme (owner's own Wangpig777/SkillManager).
# Tokens from shared/style.css: --accent #5b5bf5, --bg-page #eceff6,
# --bg-sidebar rgba(255,255,255,.62), --text-1 #26231d, radius-lg 12px.
# Owner settings: winter wallpaper on, veil 0%, immersive on,
# card glass 40% (--glass-dim .4 x frost alpha .76 = .30; Qt has no
# backdrop-filter, so cards paint a blurred wallpaper crop + white
# overlay to simulate frosted glass), fluid card 44%.
SKILLMANAGER = {
    "bg": "transparent",
    "sidebar": "rgba(255,255,255,0.44)",
    "card": "rgba(255,255,255,0.44)",
    "card_hover": "rgba(255,255,255,0.56)",
    "border": "rgba(255,255,255,0.55)",
    "text": "#26231D",
    "text2": "#57524A",
    "muted": "#57524A",
    "primary": "#5B5BF5",
    "primary_soft": "rgba(91,91,245,0.22)",
    "primary_chip_bg": "rgba(91,91,245,0.12)",
    "secondary": "#FC9B76",
    "success": "#06943D",
    "warning": "#FF9500",
    "error": "#FF3B30",
    "switch_off": "rgba(120,125,145,0.45)",
    "input_bg": "rgba(255,255,255,0.62)",
    "header_bg": "transparent",
    "dialog_bg": "#F4F5FA",
    "wallpaper": True,
    "card_radius": 14,
}

PALETTES = {"light": LIGHT, "dark": DARK, "skillmanager": SKILLMANAGER}

# Back-compat constants (app.py icon etc.) - light theme values.
BG = LIGHT["bg"]
SIDEBAR = LIGHT["sidebar"]
CARD = LIGHT["card"]
CARD_HOVER = LIGHT["card_hover"]
BORDER = LIGHT["border"]
TEXT = LIGHT["text"]
MUTED = LIGHT["muted"]
ACCENT = LIGHT["primary"]
WARN = LIGHT["warning"]
DANGER = LIGHT["error"]


def palette(mode: str) -> dict:
    """skillmanager (default) | light | dark; unknown -> light."""
    return PALETTES.get(mode, LIGHT)


def build_qss(p: dict) -> str:
    return f"""
QWidget {{
    background-color: {p['bg']};
    color: {p['text']};
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI",
                 "PingFang SC", sans-serif;
    font-size: 14px;
}}
QMainWindow {{ background-color: {p['bg']}; color: {p['text']}; }}
QLabel {{ background-color: transparent; color: {p['text']}; border: none; }}
QScrollArea {{ border: none; background-color: {p['bg']}; color: {p['text']}; }}
QScrollArea > QWidget > QWidget {{ background-color: {p['bg']}; color: {p['text']}; }}
QScrollBar:vertical {{
    background-color: transparent; color: {p['muted']}; width: 8px; margin: 2px;
}}
QScrollBar::handle:vertical {{
    background-color: {p['switch_off']}; border-radius: 4px; min-height: 36px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px; background-color: transparent; color: {p['muted']};
}}
QScrollBar:horizontal {{
    background-color: transparent; color: {p['muted']}; height: 8px; margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background-color: {p['switch_off']}; border-radius: 4px; min-width: 36px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px; background-color: transparent; color: {p['muted']};
}}
QPushButton {{
    background-color: {p['card']};
    color: {p['primary']};
    border: 1px solid {p['primary']};
    border-radius: 6px;
    padding: 5px 14px;
    min-height: 22px;
}}
QPushButton:hover {{ background-color: {p['primary_chip_bg']}; color: {p['primary']}; }}
QPushButton:pressed {{ background-color: {p['primary_soft']}; color: {p['primary']}; }}
QPushButton:disabled {{
    background-color: {p['bg']}; color: {p['muted']}; border-color: {p['border']};
}}
QPushButton[role="primary"] {{
    background-color: {p['primary']}; color: #FFFFFF; border: 1px solid {p['primary']};
}}
QPushButton[role="primary"]:hover {{ background-color: #1A88FF; color: #FFFFFF; }}
QPushButton[role="primary"]:disabled {{
    background-color: {p['switch_off']}; color: #FFFFFF; border-color: {p['switch_off']};
}}
QPushButton[role="plain"] {{
    background-color: transparent; color: {p['text']}; border: none; padding: 4px 8px;
}}
QPushButton[role="plain"]:hover {{ background-color: {p['primary_chip_bg']}; color: {p['text']}; }}
QLineEdit, QSpinBox {{
    background-color: {p['input_bg']};
    color: {p['text']};
    border: 1px solid {p['border']};
    border-radius: 6px;
    padding: 6px 10px;
    min-height: 22px;
    selection-background-color: {p['primary']};
    selection-color: #FFFFFF;
}}
QLineEdit:focus, QSpinBox:focus {{ border-color: {p['primary']}; color: {p['text']}; }}
QSpinBox::up-button, QSpinBox::down-button {{
    width: 0px; border: none; background-color: transparent; color: {p['muted']};
}}
QComboBox {{
    background-color: {p['input_bg']};
    color: {p['text']};
    border: 1px solid {p['border']};
    border-radius: 6px;
    padding: 5px 10px;
    min-height: 22px;
}}
QComboBox::drop-down {{ border: none; width: 22px; color: {p['muted']}; }}
QComboBox QAbstractItemView {{
    background-color: {p['card']};
    color: {p['text']};
    border: 1px solid {p['border']};
    selection-background-color: {p['primary']};
    selection-color: #FFFFFF;
    outline: none;
}}
QPlainTextEdit {{
    background-color: {p['card']};
    color: {p['text2']};
    border: 1px solid {p['border']};
    border-radius: 8px;
    font-family: Consolas, "Cascadia Mono", monospace;
    font-size: 12px;
    padding: 8px;
}}
QTableWidget {{
    background-color: {p['card']};
    color: {p['text']};
    border: 1px solid {p['border']};
    border-radius: 8px;
    gridline-color: {p['border']};
    selection-background-color: {p['primary_soft']};
    selection-color: {p['text']};
    outline: none;
}}
QTableWidget::item {{ padding: 4px 8px; color: {p['text']}; border: none; }}
QHeaderView::section {{
    background-color: {p['bg']};
    color: {p['muted']};
    border: none;
    border-bottom: 1px solid {p['border']};
    padding: 7px 8px;
    font-size: 12px;
}}
QProgressBar {{
    background-color: {p['border']};
    color: {p['primary']};
    border: none;
    border-radius: 2px;
    max-height: 4px;
    text-align: center;
}}
QProgressBar::chunk {{ background-color: {p['primary']}; border-radius: 2px; }}
QToolTip {{
    background-color: {p['text2']}; color: {p['bg']};
    border: none; padding: 4px 8px; border-radius: 4px;
}}
QMenu {{
    background-color: {p['card']}; color: {p['text']};
    border: 1px solid {p['border']}; border-radius: 8px; padding: 4px;
}}
QMenu::item {{ padding: 6px 22px; border-radius: 4px; color: {p['text']}; }}
QMenu::item:selected {{ background-color: {p['primary_soft']}; color: {p['text']}; }}
QMessageBox {{ background-color: {p['dialog_bg']}; color: {p['text']}; }}
QDialog {{ background-color: {p['dialog_bg']}; color: {p['text']}; }}
/* Container/card styles live here, not inline: an inline stylesheet on a
   container creates a style firewall that strips app QSS from children
   (pyside6_desktop rule 27), which broke primary buttons inside cards. */
QFrame[frameKind="sidebar"] {{
    background-color: {p['sidebar']}; color: {p['text']}; border: none;
    border-right: 1px solid {p['border']};
}}
QWidget[frameKind="header"] {{
    background-color: {p['header_bg']}; color: {p['text']};
    border-bottom: 1px solid {p['border']};
}}
QWidget[frameKind="body"] {{
    background-color: {p['bg']}; color: {p['text']};
}}
QFrame[frameKind="card"], QFrame[frameKind="ext"],
QFrame[frameKind="test"] {{
    background-color: {p['card']}; color: {p['text']}; border: none;
    border-radius: {p.get('card_radius', 8)}px;
}}
QFrame[frameKind="node"] {{
    background-color: {p['card']}; color: {p['text']}; border: none;
    border-left: 3px solid transparent;
    border-radius: {p.get('card_radius', 8)}px;
}}
QFrame[frameKind="nodeSelected"] {{
    background-color: {p['primary_soft']}; color: {p['text']}; border: none;
    border-left: 3px solid {p['primary']};
    border-radius: {p.get('card_radius', 8)}px;
}}
QFrame[frameKind="sub"] {{
    background-color: {p['card']}; color: {p['text']}; border: none;
    border-left: 3px solid {p['primary']};
    border-radius: {p.get('card_radius', 8)}px;
}}
QFrame[frameKind="banner"] {{
    background-color: #FFF4E5; color: #7A4A00;
    border: 1px solid #FFD9A8; border-radius: 8px;
}}
QFrame[frameKind="iconChip"] {{
    background-color: {p['primary_chip_bg']}; color: {p['primary']};
    border: none; border-radius: 8px;
}}
QFrame[frameKind="transparent"] {{
    background-color: transparent; color: {p['text']}; border: none;
}}
QWidget[frameKind="transparent"] {{
    background-color: transparent; color: {p['text']};
}}
"""


GLOBAL_QSS = build_qss(LIGHT)
