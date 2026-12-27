"""The style of the Insights panel, in the colours of the theme."""

from __future__ import annotations


def panel_qss(p) -> str:
    """The style sheet of the panel with its cards.

    Args:
        p (tools.theme.Palette): Colours of the theme.
    """
    return f"""
    InsightsPanel {{ background: {p.bg_primary}; border-left: 1px solid {p.border}; }}
    QFrame#iHdr {{ background: {p.bg_primary}; border-bottom: 1px solid {p.border_subtle}; }}
    QLabel#iTitleLbl {{ color: {p.text_primary}; font-size: 15px; font-weight: 600;
                       background: transparent; }}
    QLabel#iCountLbl {{ color: {p.text_muted}; font-size: 11px; background: transparent; }}
    QLabel#iScopeLbl {{ color: {p.text_secondary}; font-size: 11px; background: transparent; }}
    QLabel#iStatus {{ color: {p.text_muted}; font-size: 11px; background: transparent;
                     padding: 6px 14px 0 14px; }}
    QLabel#iPlaceholder {{ color: {p.text_secondary}; font-size: 12px; background: transparent;
                          padding: 28px 12px; }}
    QToolButton#iTypesBtn {{ background: {p.bg_secondary}; color: {p.text_primary};
                            border: 1px solid {p.border}; border-radius: 6px;
                            padding: 4px 10px; font-size: 11px; }}
    QToolButton#iTypesBtn:hover {{ border-color: {p.accent}; }}
    QToolButton#iTypesBtn::menu-indicator {{ image: none; width: 0; }}
    QPushButton#iRefreshBtn {{ background: transparent; color: {p.text_secondary};
                              border: 1px solid {p.border_subtle}; border-radius: 6px; }}
    QPushButton#iRefreshBtn:hover {{ color: {p.text_primary}; border-color: {p.accent}; }}
    QPushButton#iRefreshBtn:disabled {{ color: {p.disabled}; }}
    QFrame#insightCard {{ background: {p.bg_secondary}; border: 1px solid {p.border_subtle};
                         border-radius: 10px; }}
    QFrame#insightCard:hover {{ border-color: {p.border_strong}; }}
    QFrame#insightCard QLabel {{ background: transparent; }}
    QLabel#iCardTitle {{ color: {p.text_primary}; font-size: 13px; font-weight: 600; }}
    QLabel#iCardBody {{ color: {p.text_secondary}; font-size: 11px; }}
    QLabel#iMuted {{ color: {p.text_muted}; font-size: 10px; }}
    QPushButton#iAddBtn {{ background: {p.accent}; color: {p.text_inverse};
                          border: 1px solid {p.accent}; border-radius: 6px;
                          padding: 4px 9px; font-size: 11px; font-weight: 600; }}
    QPushButton#iAddBtn:hover {{ background: {p.accent_hover}; border-color: {p.accent_hover}; }}
    QPushButton#iAddBtn:disabled {{ background: transparent; color: {p.success};
                                  border-color: {p.success}; }}
    QPushButton#iFigureBtn {{ background: transparent; color: {p.text_primary};
                             border: 1px solid {p.border}; border-radius: 6px;
                             padding: 4px 9px; font-size: 11px; }}
    QPushButton#iFigureBtn:hover {{ color: {p.accent}; border-color: {p.accent}; }}
    QPushButton#iFigureBtn:disabled {{ color: {p.success}; border-color: {p.success}; }}
    QPushButton#iNewBar {{ background: {p.accent_soft}; color: {p.accent}; border: none;
                          border-bottom: 1px solid {p.border_subtle}; padding: 6px 14px;
                          font-size: 11px; font-weight: 600; text-align: left; }}
    QPushButton#iNewBar:hover {{ background: {p.accent}; color: {p.text_inverse}; }}
    QFrame#iDetails {{ background: {p.bg_primary}; border: 1px solid {p.border_subtle};
                      border-radius: 6px; }}
    QFrame#iStrip {{ background: {p.bg_primary}; border: 1px solid {p.border_subtle};
                    border-radius: 6px; }}
    QLabel#iStripKey {{ color: {p.text_muted}; font-size: 10px; }}
    QLabel#iStripValue {{ color: {p.text_primary}; font-size: 11px; font-weight: 600; }}
    QLabel#iStripOk {{ color: {p.success}; font-size: 11px; font-weight: 600; }}
    QLabel#iStripBad {{ color: {p.danger}; font-size: 11px; font-weight: 600; }}
    QLabel#iStripNote {{ color: {p.danger}; font-size: 10px; }}
    QLabel#iDetailKey {{ color: {p.text_muted}; font-size: 10px; }}
    QLabel#iDetailValue {{ color: {p.text_primary}; font-size: 10px; }}
    QLabel#iDetailText {{ color: {p.text_secondary}; font-size: 11px; }}
    QProgressBar#iBar {{ background: {p.bg_primary}; border: none; }}
    QProgressBar#iBar::chunk {{ background: {p.accent}; }}
    QWidget#iCardW {{ background: {p.bg_primary}; }}
    QScrollArea {{ border: none; background: {p.bg_primary}; }}
    QScrollBar:vertical {{ background: transparent; width: 6px; }}
    QScrollBar::handle:vertical {{ background: {p.border}; border-radius: 3px; min-height: 24px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    """
