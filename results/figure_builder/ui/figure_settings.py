"""The window with the size, the fonts and the palette of the whole figure."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFontComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QWidget,
)

from results.figure_builder.core import styles as S
from results.figure_builder.ui.icons import swatch_icon
from results.figure_builder.ui.widgets import ColorButton


class FigureSettingsDialog(QDialog):
    """Page size, fonts, text sizes, title, palette and panel letters."""

    def __init__(self, figcfg: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Figure settings')
        self.cfg = dict(figcfg)
        form = QFormLayout(self)
        form.setLabelAlignment(Qt.AlignRight)
        self.width = QDoubleSpinBox()
        self.width.setRange(1, 40)
        self.width.setDecimals(2)
        self.width.setSuffix(' in')
        self.width.setValue(float(self.cfg['width']))
        self.height = QDoubleSpinBox()
        self.height.setRange(1, 40)
        self.height.setDecimals(2)
        self.height.setSuffix(' in')
        self.height.setValue(float(self.cfg['height']))
        self.cm = QLabel('')
        size = QWidget()
        sl = QHBoxLayout(size)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.addWidget(self.width)
        sl.addWidget(QLabel('×'))
        sl.addWidget(self.height)
        sl.addWidget(self.cm)
        self.width.valueChanged.connect(self._update_cm)
        self.height.valueChanged.connect(self._update_cm)
        self._update_cm()
        form.addRow('Size', size)
        preset = QComboBox()
        preset.addItem('Choose a preset size…', None)
        for name, wh in S.SIZE_PRESETS.items():
            preset.addItem(name, wh)
        preset.currentIndexChanged.connect(
            lambda _i: preset.currentData() and (self.width.setValue(preset.currentData()[0]),
                                                 self.height.setValue(preset.currentData()[1])))
        form.addRow('', preset)
        self.title = QLineEdit(self.cfg.get('title', ''))
        self.title.setPlaceholderText('optional')
        form.addRow('Figure title', self.title)
        self.font = QFontComboBox()
        self.font.setCurrentText(self.cfg.get('font_family') or 'DejaVu Sans')
        form.addRow('Font', self.font)
        self.font_size = self._spin(int(self.cfg.get('font_size') or 11), 5, 48)
        form.addRow('Base text size', self.font_size)
        self.title_size = self._spin(int(self.cfg.get('title_size') or 0), 0, 60, 'auto')
        form.addRow('Panel titles', self.title_size)
        self.label_size = self._spin(int(self.cfg.get('label_size') or 0), 0, 60, 'auto')
        form.addRow('Axis labels', self.label_size)
        self.tick_size = self._spin(int(self.cfg.get('tick_size') or 0), 0, 60, 'auto')
        form.addRow('Tick labels', self.tick_size)
        self.axes_lw = QDoubleSpinBox()
        self.axes_lw.setRange(0.2, 4)
        self.axes_lw.setSingleStep(0.1)
        self.axes_lw.setValue(float(self.cfg.get('axes_linewidth') or 0.8))
        form.addRow('Axis line width', self.axes_lw)
        self.palette = QComboBox()
        for name, cols in S.PALETTES.items():
            self.palette.addItem(swatch_icon(cols), name, name)
        self.palette.setIconSize(QSize(64, 14))
        self.palette.setCurrentIndex(max(0, self.palette.findData(self.cfg.get('palette', 'Default'))))
        form.addRow('Colour palette', self.palette)
        self.letters = QCheckBox('Label panels')
        self.letters.setChecked(bool(self.cfg.get('panel_letters', True)))
        self.letter_style = QComboBox()
        for k in ('a', 'A', '(a)', '(A)', 'a)'):
            self.letter_style.addItem(k, k)
        self.letter_style.setCurrentIndex(max(0, self.letter_style.findData(self.cfg.get('letter_style', 'a'))))
        self.letter_size = self._spin(int(self.cfg.get('letter_size') or 0), 0, 60, 'auto')
        lw = QWidget()
        ll = QHBoxLayout(lw)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(self.letters)
        ll.addWidget(self.letter_style)
        ll.addWidget(QLabel('size'))
        ll.addWidget(self.letter_size)
        ll.addStretch()
        form.addRow('Panel letters', lw)
        self.label_style = QComboBox()
        for k, label in [('isotope', 'Isotope (¹⁰⁷Ag)'), ('symbol', 'Symbol (Ag)'),
                         ('raw', 'As written (107Ag)')]:
            self.label_style.addItem(label, k)
        self.label_style.setCurrentIndex(max(0, self.label_style.findData(self.cfg.get('label_style', 'isotope'))))
        form.addRow('Isotope labels', self.label_style)
        self.bg = ColorButton(self.cfg.get('background') or '#ffffff')
        form.addRow('Background', self.bg)
        self.ink = ColorButton(self.cfg.get('ink') or '', allow_none=True)
        self.ink.setToolTip('Colour of all text, axes and ticks (empty = black)')
        form.addRow('Text and axes colour', self.ink)
        self.sketchy = QCheckBox('Hand-drawn lines (wobbly, for fun)')
        self.sketchy.setChecked(bool(self.cfg.get('sketchy')))
        form.addRow('', self.sketchy)
        self.dpi = QSpinBox()
        self.dpi.setRange(72, 1200)
        self.dpi.setValue(int(self.cfg.get('dpi') or 300))
        form.addRow('Copy resolution (dpi)', self.dpi)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    @staticmethod
    def _spin(value, lo, hi, special=None):
        s = QSpinBox()
        s.setRange(lo, hi)
        if special:
            s.setSpecialValueText(special)
        s.setValue(value)
        return s

    def _update_cm(self):
        self.cm.setText(f'= {self.width.value() * 2.54:.1f} × {self.height.value() * 2.54:.1f} cm')

    def collect(self) -> dict:
        """Return the edited figure settings."""
        out = dict(self.cfg)
        out.update(width=self.width.value(), height=self.height.value(),
                   title=self.title.text(), font_family=self.font.currentText(),
                   font_size=self.font_size.value(), title_size=self.title_size.value(),
                   label_size=self.label_size.value(), tick_size=self.tick_size.value(),
                   axes_linewidth=self.axes_lw.value(), palette=self.palette.currentData(),
                   panel_letters=self.letters.isChecked(),
                   letter_style=self.letter_style.currentData(),
                   letter_size=self.letter_size.value(),
                   label_style=self.label_style.currentData(),
                   background=self.bg.color() or '#ffffff', dpi=self.dpi.value(),
                   ink=self.ink.color() or '', sketchy=self.sketchy.isChecked())
        return out
