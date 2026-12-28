"""The colours, sizes and style sheets of the results canvas."""

from PySide6.QtGui import QBrush, QColor, QFont, QKeySequence, QPen

from tools.theme import theme as _app_theme


class DS:

    BG_PRIMARY    = "#0F172A"
    BG_SECONDARY  = "#1E293B"
    BG_SURFACE    = "#1E293B"
    BG_ELEVATED   = "#334155"
    BG_INPUT      = "#0F172A"

    TEXT_PRIMARY   = "#F1F5F9"
    TEXT_SECONDARY = "#94A3B8"
    TEXT_MUTED     = "#64748B"
    TEXT_ON_ACCENT = "#FFFFFF"

    ACCENT         = "#3B82F6"
    ACCENT_HOVER   = "#60A5FA"
    ACCENT_ACTIVE  = "#2563EB"
    ACCENT_LIGHT   = "#1E3A5F"

    SUCCESS  = "#22C55E"
    SUCCESS_BG = "#052E16"
    WARNING  = "#F59E0B"
    WARNING_BG = "#422006"
    ERROR    = "#EF4444"
    ERROR_BG = "#450A0A"

    PURPLE   = "#A855F7"
    PINK     = "#EC4899"
    TEAL     = "#14B8A6"
    ORANGE   = "#F97316"
    INDIGO   = "#6366F1"
    CYAN     = "#06B6D4"

    BORDER         = "#334155"
    BORDER_SUBTLE  = "#1E293B"
    BORDER_FOCUS   = "#3B82F6"

    HDR_DATA     = ("#6366F1", "#4F46E5")
    HDR_VIZ      = ("#8B5CF6", "#7C3AED")
    HDR_AI       = ("#EC4899", "#DB2777")
    HDR_BATCH    = ("#14B8A6", "#0D9488")

    ICON_DIAMETER   = 75         
    NODE_W          = 130
    NODE_H          = 105
    NODE_RADIUS     = 12
    NODE_HEADER_H   = 36
    ANCHOR_R        = 8
    PORT_R          = 5
    PORT_NEAR_R     = 30
    PORT_NEAR_SCALE = 1.9
    GRID_SIZE       = 24
    GRID_DOT_ALPHA  = 35

    FONT_FAMILY   = "Segoe UI"
    FONT_TITLE    = 12
    FONT_BODY     = 11
    FONT_SMALL    = 10
    FONT_TINY     = 9

    SHADOW_BLUR   = 20
    SHADOW_OFFSET = 4
    SHADOW_COLOR  = QColor(0, 0, 0, 90)

    ANIM_FAST = 120
    ANIM_NORMAL = 200
    ANIM_SLOW = 350

    @staticmethod
    def font(size=None, bold=False):
        f = QFont(DS.FONT_FAMILY, size or DS.FONT_BODY)
        if bold:
            f.setWeight(QFont.Weight.DemiBold)
        return f

    @staticmethod
    def pen(color, width=1.0):
        return QPen(QColor(color), width)

    @staticmethod
    def brush(color):
        return QBrush(QColor(color))


def dialog_style():
    """Dialog stylesheet synced to the current app theme. The canvas itself
    (nodes, links, grid) keeps the DS design system — those are intentionally
    always-dark like the canvas in Figma or Final Cut. But pop-up dialogs
    should match whichever theme the user has chosen.
    """
    from tools.theme import theme as _app_theme
    p = _app_theme.palette
    return f"""
    QDialog {{
        background: {p.bg_primary};
        color: {p.text_primary};
        font-family: '{DS.FONT_FAMILY}';
    }}
    QTabWidget::pane {{
        border: 1px solid {p.border};
        border-radius: 6px;
        background: {p.bg_secondary};
    }}
    QTabBar::tab {{
        background: {p.bg_tertiary};
        color: {p.text_secondary};
        padding: 8px 20px;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        margin-right: 2px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{
        background: {p.bg_secondary};
        color: {p.accent};
        border-bottom: 2px solid {p.accent};
    }}
    QLabel {{ color: {p.text_primary}; }}
    QPushButton {{
        background: {p.bg_tertiary};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 6px;
        padding: 8px 16px;
        font-weight: 600;
        font-size: 12px;
    }}
    QPushButton:hover {{
        background: {p.accent_soft};
        border-color: {p.accent};
    }}
    QTableWidget {{
        background: {p.bg_secondary};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 6px;
        gridline-color: {p.border_subtle};
        selection-background-color: {p.accent};
        selection-color: {p.text_inverse};
        alternate-background-color: {p.bg_tertiary};
    }}
    QHeaderView::section {{
        background: {p.bg_tertiary};
        color: {p.text_primary};
        padding: 10px;
        border: 1px solid {p.border_subtle};
        font-weight: 600;
    }}
    QCheckBox {{ color: {p.text_primary}; }}
    QCheckBox::indicator {{
        width: 18px; height: 18px;
        border-radius: 4px;
        border: 2px solid {p.border};
        background: {p.bg_secondary};
    }}
    QCheckBox::indicator:checked {{
        background: {p.accent};
        border-color: {p.accent};
    }}
    QLineEdit {{
        background: {p.bg_secondary};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 6px;
        padding: 8px 12px;
    }}
    QLineEdit:focus {{ border: 2px solid {p.accent}; }}
    QDialogButtonBox QPushButton {{ min-width: 90px; }}
    QScrollArea#sampleScroll {{ border: 1px solid {p.border}; border-radius: 6px; background: {p.bg_secondary}; }}
    QWidget#sampleList, QWidget#sampleViewport {{ background: {p.bg_secondary}; }}
    QPushButton#sampleStep {{ padding: 0; font-size: 13px; }}
    QPushButton#sampleAction {{ padding: 2px 12px; font-size: 12px; }}
    """


def chrome_style(glass=False):
    """Stylesheet for the canvas dialog chrome (header, palette, statusbar).
    The canvas itself (nodes/links/grid) stays always-dark like Figma.

    Args:
        glass (bool): The window has the frosted backdrop: the window is clear,
            the node palette column is a translucent tint and the main column
            stays opaque.
    """
    p = _app_theme.palette
    if glass:
        from tools.theme import glass_rgba
        dialog_bg = "transparent"
        palette_bg = glass_rgba(p, p.bg_secondary)
    else:
        dialog_bg = p.bg_primary
        palette_bg = p.bg_secondary
    return f"""
    QDialog {{
        background: {p.bg_primary};
    }}
    QDialog#canvasResultsDialog {{
        background: {dialog_bg};
    }}
    QWidget#chromeMain {{
        background: {p.bg_primary};
    }}
    QSplitter#canvasSplitter::handle {{
        background: {p.border};
        margin: 0 2px;
    }}
    QSplitter#canvasSplitter::handle:hover {{
        background: {p.accent};
        margin: 0 1px;
    }}
    QFrame#chromeHeader {{
        background: {p.bg_secondary};
        border-bottom: 1px solid {p.border};
    }}
    QFrame#chromePalette {{
        background: {palette_bg};
        border-right: 1px solid {p.border};
    }}
    QFrame#chromeStatus {{
        background: {p.bg_secondary};
        border-top: 1px solid {p.border};
    }}
    QLabel {{
        color: {p.text_primary};
        background: transparent;
    }}
    QPushButton {{
        background: {p.bg_tertiary};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 6px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background: {p.accent_soft};
        border-color: {p.accent};
        color: {p.accent};
    }}
    QLineEdit {{
        background: {p.bg_tertiary};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 8px 12px;
        font-size: 12px;
    }}
    QLineEdit:focus {{ border: 2px solid {p.accent}; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollBar:vertical {{
        background: {p.bg_secondary}; width: 6px; border-radius: 3px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.border}; border-radius: 3px; min-height: 20px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {p.text_muted}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QSplitter::handle {{ background: {p.border}; width: 1px; }}
    """


GROUP_TAG_COLORS = ['#0072B2', '#E69F00', '#009E73', '#D55E00', '#CC79A7', '#56B4E9', '#8C6D31', '#999999']


def restyle(widget, css):
    """Give a widget a style sheet, unless it already has that one."""
    if widget.styleSheet() != css:
        widget.setStyleSheet(css)


def menu_style():
    """The style sheet of the menus of the canvas."""
    p = _app_theme.palette
    return f"""
    QMenu {{
        background: {p.bg_secondary};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 4px;
        color: {p.text_primary};
        font-family: '{DS.FONT_FAMILY}';
        font-size: 12px;
    }}
    QMenu::item {{
        padding: 8px 24px 8px 12px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{
        background: {p.accent_soft};
        color: {p.text_primary};
    }}
    QMenu::separator {{
        height: 1px;
        background: {p.border};
        margin: 4px 8px;
    }}
    """


def mixed(one, other):
    """The colour between two others.

    Args:
        one (str): A colour, such as ``"#F97316"``.
        other (str): Another one.

    Returns:
        QColor: The colour.
    """
    one, other = QColor(one), QColor(other)
    return QColor(*((a + b) // 2 for a, b in zip(one.getRgb()[:3], other.getRgb()[:3])))


def keys(shortcut):
    """A shortcut as it is written on this computer: ``"Ctrl+L"`` is ``"⌘L"`` on a Mac."""
    return QKeySequence(shortcut).toString(QKeySequence.SequenceFormat.NativeText)
