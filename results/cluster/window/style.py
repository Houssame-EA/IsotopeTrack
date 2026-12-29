"""The style of the clustering window in the colours of the app."""

from __future__ import annotations

from PySide6.QtGui import QColor

from widget.modern_controls import check_icon, chevron_icon


def soft_accent(p):
    """Return the accent colour as a light tint, for what the mouse is over.

    Args:
        p (dict): Plot palette (see :func:`results.cluster.look.current_plot_palette`).

    Returns:
        str: The colour for a stylesheet.
    """
    ac = QColor(p['accent'])
    return f"rgba({ac.red()}, {ac.green()}, {ac.blue()}, 0.15)"


def window_style(p):
    """Return the stylesheet of the clustering window.

    Args:
        p (dict): Plot palette (see :func:`results.cluster.look.current_plot_palette`).

    Returns:
        str: The stylesheet.
    """
    soft = soft_accent(p)
    strong = QColor(p['accent']).darker(115).name()
    dc = QColor(p['danger'])
    down = chevron_icon(p['text_muted'], False)
    up = chevron_icon(p['text_muted'], True)
    danger_soft = f"rgba({dc.red()}, {dc.green()}, {dc.blue()}, 0.12)"
    return f"""
    QDialog, QWidget {{
        background: {p['bg']};
        color: {p['text']};
    }}
    QFrame#toolbar {{
        background: {p['surface']};
        border-bottom: 1px solid {p['border']};
    }}
    QFrame#statusbar {{
        background: {p['surface']};
        border-top: 1px solid {p['border']};
    }}
    QLabel {{ color: {p['text']}; background: transparent; }}
    QComboBox {{
        background: {p['bg']}; color: {p['text']};
        border: 1px solid {p['border_str']};
        border-radius: 4px; padding: 3px 6px;
    }}
    QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: {p['accent']}; }}
    QComboBox::drop-down {{ border: none; width: 20px; }}
    QComboBox::down-arrow {{ image: url({down}); width: 10px; height: 10px; }}
    QComboBox:disabled {{ color: {p['text_muted']};
        background: {p['surface_alt']}; }}
    QComboBox QAbstractItemView {{
        background: {p['bg']}; color: {p['text']};
        selection-background-color: {p['accent']};
        selection-color: white;
    }}
    QSpinBox, QDoubleSpinBox {{
        background: {p['bg']}; color: {p['text']};
        border: 1px solid {p['border_str']};
        border-radius: 4px; padding: 2px 4px;
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button {{
        subcontrol-origin: border; subcontrol-position: top right;
        width: 18px; border: none; background: transparent;
    }}
    QSpinBox::down-button, QDoubleSpinBox::down-button {{
        subcontrol-origin: border; subcontrol-position: bottom right;
        width: 18px; border: none; background: transparent;
    }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({up}); width: 8px; height: 8px; }}
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
        image: url({down}); width: 8px; height: 8px;
    }}
    QLineEdit {{
        background: {p['bg']}; color: {p['text']};
        border: 1px solid {p['border_str']}; border-radius: 4px; padding: 3px 6px;
    }}
    QLineEdit:focus {{ border-color: {p['accent']}; }}
    QGroupBox {{
        border: 1px solid {p['border']}; border-radius: 6px;
        margin-top: 22px; padding: 6px 4px 4px 4px; font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin; subcontrol-position: top left;
        padding: 2px 4px; color: {p['text']}; background: transparent;
    }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
    QScrollBar::handle {{ background: {p['border_str']}; border-radius: 4px; margin: 1px; }}
    QScrollBar::handle:vertical {{ min-height: 28px; }}
    QScrollBar::handle:horizontal {{ min-width: 28px; }}
    QScrollBar::handle:hover {{ background: {p['text_muted']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QCheckBox {{ color: {p['text']}; background: transparent; }}
    QCheckBox:disabled {{ color: {p['text_muted']}; }}
    QCheckBox::indicator {{
        width: 14px; height: 14px; border-radius: 3px;
    }}
    QCheckBox::indicator:unchecked {{
        border: 1px solid {p['border_str']}; background: {p['surface']};
    }}
    QCheckBox::indicator:checked {{
        border: 1px solid {p['accent']}; background: {p['accent']};
        image: url({check_icon('#ffffff')});
    }}
    QCheckBox::indicator:disabled {{
        border: 1px solid {p['border']}; background: transparent;
    }}
    QSlider::groove:horizontal {{
        height: 4px; border-radius: 2px;
        background: {p['border_str']};
    }}
    QSlider::sub-page:horizontal {{
        height: 4px; border-radius: 2px;
        background: {p['accent']};
    }}
    QSlider::handle:horizontal {{
        background: {p['accent']};
        width: 14px; margin: -6px 0; border-radius: 7px;
    }}
    QSlider::handle:horizontal:disabled {{
        background: {p['disabled']};
    }}
    QProgressBar {{
        border: 1px solid {p['border_str']};
        border-radius: 4px; background: {p['surface_alt']};
        text-align: center; color: {p['text']};
    }}
    QProgressBar::chunk {{
        background: {p['accent']}; border-radius: 3px;
    }}
    QTabWidget::pane {{
        border: 1px solid {p['border']};
        background: {p['bg']};
    }}
    QTabBar::tab {{
        padding: 6px 18px; font-size: 12px;
        color: {p['text_muted']};
        background: {p['surface']};
        border: 1px solid {p['border']};
        border-bottom: none;
        border-top-left-radius: 4px; border-top-right-radius: 4px;
        margin-right: 2px;
    }}
    QTabBar::tab:selected {{
        font-weight: bold; color: {p['text']};
        background: {p['bg']};
    }}
    QTableView {{
        background: {p['bg']}; color: {p['text']};
        alternate-background-color: {p['surface_alt']};
        border: 1px solid {p['border']}; border-radius: 6px;
        gridline-color: {p['border']};
        selection-background-color: {p['accent']};
        selection-color: white;
    }}
    QTableView#groups {{
        background: {p['plot_bg']}; border: 1px solid {p['border']}; border-radius: 10px;
        selection-background-color: transparent; selection-color: {p['text']}; outline: none;
    }}
    QTableView#groups QHeaderView {{ background: transparent; }}
    QTableView#groups QHeaderView::section {{
        background: transparent; color: {p['text_muted']}; border: none;
        border-bottom: 1px solid {p['border']}; padding: 9px 10px; font-weight: 600;
    }}
    QFrame#card {{ background: {p['plot_bg']}; border: 1px solid {p['border']}; border-radius: 10px; }}
    QFrame#card QWidget {{ background: transparent; }}
    QFrame#card QPushButton {{ background: {p['surface_alt']}; }}
    QScrollArea#side, QWidget#clear {{ background: transparent; border: none; }}
    QSplitter::handle {{ background: transparent; }}
    QLabel#question {{ padding-top: 8px; }}
    QFrame#card QLabel#said {{ background: {soft}; border-radius: 8px; padding: 9px 12px; }}
    QPushButton#menuBtn {{ padding: 4px 26px 4px 12px; }}
    QPushButton#menuBtn::menu-indicator {{
        image: url({down}); width: 10px; height: 10px;
        subcontrol-origin: padding; subcontrol-position: center right; right: 9px;
    }}
    QHeaderView::section {{
        background: {p['surface_alt']}; color: {p['text']};
        border: 1px solid {p['border']}; padding: 3px;
    }}
    QMenu {{
        background: {p['bg']}; color: {p['text']};
        border: 1px solid {p['border_str']};
    }}
    QMenu::item:selected {{
        background: {p['accent']}; color: white;
    }}
    QScrollArea {{ background: {p['bg']}; border: none; }}
    QPushButton {{
        background: {p['surface_alt']}; color: {p['text']};
        border: 1px solid {p['border_str']}; border-radius: 6px;
        padding: 4px 14px; font-weight: 600; font-size: 12px;
    }}
    QPushButton:hover {{ background: {soft}; border-color: {p['accent']}; }}
    QPushButton:default {{
        background: {p['accent']}; color: white; border-color: {p['accent']};
    }}
    QPushButton:disabled {{ color: {p['text_muted']}; border-color: {p['border']}; }}
    QPushButton#toolBtn {{
        background: {p['surface_alt']}; color: {p['text']};
        border: 1px solid {p['border_str']}; border-radius: 6px;
        padding: 4px 12px; font-weight: 600; font-size: 12px;
    }}
    QPushButton#toolBtn:hover {{ background: {soft}; border-color: {p['accent']}; }}
    QPushButton#toolBtn:disabled {{
        color: {p['text_muted']}; border-color: {p['border']};
    }}
    QPushButton#primaryBtn {{
        background: {p['accent']}; color: white;
        border: 1px solid {p['accent']}; border-radius: 6px;
        padding: 4px 14px; font-weight: 700; font-size: 12px;
    }}
    QPushButton#primaryBtn:hover {{ background: {strong}; }}
    QPushButton#primaryBtn:disabled {{
        background: {p['surface_alt']}; color: {p['text_muted']};
        border-color: {p['border']};
    }}
    QPushButton#stopBtn {{
        background: transparent; color: {p['danger']};
        border: 1px solid {p['danger']}; border-radius: 6px;
        padding: 2px 14px; font-weight: 700; font-size: 12px;
    }}
    QPushButton#stopBtn:hover {{ background: {danger_soft}; }}
    QPushButton#stopBtn:disabled {{
        color: {p['text_muted']}; border-color: {p['border']};
    }}
    """
