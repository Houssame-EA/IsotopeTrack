"""The dilution of each sample, wherever samples are listed.

The Dilution Factor window and the export window share one list
(:class:`DilutionList`) and store what is typed: that is the sample's dilution.
The Single Sample and Multi-Sample nodes show it too (:class:`ShowsDilutions`);
a dilution typed there is kept by the node and never stored.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from tools.theme import theme as _theme
from utils.dilution import (
    combined_meta, detect_dilution_for_sample, normalize_factor, set_sample_dilution,
)
from widget.row_highlight import RowHighlight, SampleName, checkbox_style, style_sample_scroll

_SUPERSCRIPTS = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")

UNKNOWN_VOLUME = {"volume_ml": 0.0, "te_available": False}


@dataclass
class SampleDilution:
    """The dilution of one listed sample.

    Attributes:
        value (float | None): The dilution shown first; None when not known.
        stored (float | None): The sample's own dilution, None when never set.
        detected (float | None): The dilution its name or file says.
        meta (Callable[[], dict] | None): Its volume and whether a transport
            rate is known.
    """

    value: float | None
    stored: float | None
    detected: float | None
    meta: Callable[[], dict] | None = None


def parse_factor(text):
    """The dilution a text says: ``100``, ``100x``, ``100×`` or ``1:100``.

    Args:
        text (str): What was typed.

    Returns:
        float | None: The factor, at least 1, or None when the text is not one.
    """
    found = re.fullmatch(r"\s*(?:1\s*[:/]\s*)?(\d+(?:[.,]\d+)?(?:e\+?\d+)?)\s*[x×]?\s*",
                         str(text), re.IGNORECASE)
    if not found:
        return None
    value = float(found.group(1).replace(",", "."))
    return value if value >= 1 else None


def factor_text(value):
    """A dilution as shown in a field, or an empty text for None."""
    return "" if value is None else f"{value:.10g}×"


class DilutionEdit(QLineEdit):
    """A field to type a dilution in; Enter never presses a button of its window."""

    def __init__(self, hint):
        """Build the field.

        Args:
            hint (str): Text shown while it is empty.
        """
        super().__init__()
        self.setPlaceholderText(hint)

    def keyPressEvent(self, event):
        """Keep Enter from reaching the window's default button."""
        super().keyPressEvent(event)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            event.accept()


def _concentration_text(value):
    """A concentration such as ``1.46 × 10⁶``."""
    mantissa, exponent = f"{value:.2e}".split("e")
    return f"{mantissa} × 10{str(int(exponent)).translate(_SUPERSCRIPTS)}"


class DilutionField(QWidget):
    """One sample's dilution, with a note telling where it comes from."""

    def __init__(self, place, changed, in_node):
        """Build the field.

        Args:
            place (SampleDilution): The sample's dilution.
            changed (callable): Called after the dilution was changed.
            in_node (bool): Whether it is only for a node; clearing it then
                gives the sample's own dilution back.
        """
        super().__init__()
        self.place = place
        self.value = place.value
        self.in_node = in_node
        self._changed = changed
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)
        self.edit = DilutionEdit("Dilution…")
        self.edit.setFixedSize(82, 24)
        self.edit.setToolTip(
            "How many times the sample was diluted: 100, 100x or 1:100.\n"
            "Particles/mL is multiplied by it. "
            + ("Typed here, it is used by this node only, until the sample's\n"
               "dilution is changed in Tools → Dilution Factor. Clear it to use that one again."
               if in_node else "Leave it empty when it is not known."))
        self.edit.editingFinished.connect(self.take_typed)
        self.note = QLabel()
        self.note.setFixedWidth(70)
        row.addWidget(self.edit)
        row.addWidget(self.note)
        self._show()

    def set_value(self, value):
        """Use another dilution, or None for the sample's own one or none."""
        if value is None and self.in_node:
            value = self.place.stored
        changed = value != self.value
        self.value = value
        self._show()
        if changed:
            self._changed()

    def take_typed(self):
        """Take over what was typed; a text that is not a dilution is undone."""
        text = self.edit.text().strip()
        value = parse_factor(text)
        self.set_value(self.value if text and value is None else value)

    def _note(self):
        """The note beside the field, and whether it asks for attention."""
        detected = self.place.detected
        if self.in_node and self.value != self.place.stored:
            return "this node", False
        if detected is None:
            return "", False
        if self.value != detected:
            return f"name: {detected:g}×", True
        return ("", False) if self.in_node else ("from name", False)

    def _show(self):
        """Show the dilution and its note."""
        p = _theme.palette
        note, attention = self._note()
        self.edit.setText(factor_text(self.value))
        self.edit.setStyleSheet(
            f"QLineEdit {{ background:{p.bg_tertiary}; color:{p.text_primary};"
            f" border:1px solid {p.border}; border-radius:4px; padding:2px 6px; font-size:11px; }}"
            f"QLineEdit:focus {{ border-color:{p.accent}; }}")
        self.note.setText(note)
        self.note.setStyleSheet(f"color:{p.warning if attention else p.text_muted};"
                                f" font-size:10px; background:transparent;")


class DilutionColumn:
    """The dilution fields of one list of samples."""

    def __init__(self, places, changed, in_node=False):
        """Build one field per sample.

        Args:
            places (dict[str, SampleDilution]): Listed sample to its dilution.
            changed (callable): Called after any dilution was changed.
            in_node (bool): Whether the dilutions are only for a node.
        """
        self._changed = changed
        self._held = False
        self._meta = {}
        self.fields = {s: DilutionField(place, self._one_changed, in_node)
                       for s, place in places.items()}

    def _one_changed(self):
        if not self._held:
            self._changed()

    def set_values(self, values):
        """Change several dilutions, and report it once.

        Args:
            values (dict[str, float | None]): Sample to its dilution.
        """
        self._held = True
        try:
            for sample, value in values.items():
                if sample in self.fields:
                    self.fields[sample].set_value(value)
        finally:
            self._held = False
        self._changed()

    def values(self):
        """The dilution of every sample, with what was typed last."""
        for field in self.fields.values():
            field.take_typed()
        return {s: f.value for s, f in self.fields.items()}

    def own(self):
        """The dilutions a node uses instead of the samples' own.

        Returns:
            dict[str, list[float]]: Sample to the node's dilution and the
            sample's own dilution it replaces.
        """
        return {s: [value, self.fields[s].place.stored or 1.0]
                for s, value in self.values().items()
                if value is not None and value != self.fields[s].place.stored}

    def meta(self, sample):
        """Concentration metadata of a sample with the dilution now in its field."""
        if sample not in self._meta:
            read = self.fields[sample].place.meta
            self._meta[sample] = (read() if read else None) or UNKNOWN_VOLUME
        return {**self._meta[sample], "dilution_factor": self.fields[sample].value or 1.0}

    def summary(self, groups, counts):
        """What the dilutions mean for the ticked samples, one sentence each.

        Args:
            groups (dict[str, list[str]]): Name of what is plotted to its samples.
            counts (dict[str, int]): Particles of each sample.

        Returns:
            list[str]: The sentences; empty when there is nothing to say.
        """
        lines = []
        members = [s for names in groups.values() for s in names if s in self.fields]
        for name, samples in groups.items():
            factors = sorted({self.meta(s)["dilution_factor"] for s in samples if s in self.fields})
            if len(factors) < 2:
                continue
            meta = combined_meta([self.meta(s) for s in samples])
            line = (f'"{name}" mixes {" and ".join(factor_text(f) for f in factors)}: '
                    f"each sample counts with its own dilution")
            if meta["te_available"] and meta["volume_ml"] > 0:
                total = sum(counts.get(s, 0) for s in samples)
                per_ml = total * meta["dilution_factor"] / meta["volume_ml"]
                line += f" → {_concentration_text(per_ml)} particles/mL (all particles)"
            lines.append(line)
        unset = [s for s in members if self.fields[s].value is None]
        if unset and any(self.meta(s)["te_available"] for s in unset):
            lines.append(f"No dilution set for {len(unset)} of {len(members)} "
                         f"sample{'s' if len(members) != 1 else ''}: used as 1×")
        return lines


class AppliesDilution:
    """One dilution for all highlighted rows, typed in the action bar.

    Goes before :class:`RowHighlight`; the list provides ``self.dilution``.
    """

    def _apply_init(self):
        """Build the field shown in the action bar."""
        self._typed = DilutionEdit("100, 1:100…")
        self._typed.setFixedSize(92, 28)
        self._typed.returnPressed.connect(self.apply_typed)
        self._typed.textChanged.connect(self._show_can_apply)
        self._typed.textEdited.connect(self._own_text)
        self._typed_own = False
        for sample, field in self.dilution.fields.items():
            self._hl_track_field(sample, field.edit)
            field.edit.textEdited.connect(
                lambda _text, s=sample: self._offer(s) if s in self._highlighted else None)
            field.edit.setContextMenuPolicy(Qt.CustomContextMenu)
            field.edit.customContextMenuRequested.connect(
                lambda pos, s=sample: self._field_menu(s, pos))

    def _own_text(self, text):
        """Remember that the dilution in the bar was typed there."""
        self._typed_own = bool(text.strip())

    def _offer(self, sample):
        """Put a sample's dilution in the bar, ready to apply to others.

        A dilution typed in the bar and not applied yet stays, and so does
        the last one when the sample has none.
        """
        field = self.dilution.fields.get(sample)
        value = parse_factor(field.edit.text()) if field is not None else None
        if value is not None and not self._typed_own:
            self._typed.setText(f"{value:.10g}")

    def _hl_click(self, sample, modifiers):
        """Highlight, and offer the dilution of the first clicked sample."""
        super()._hl_click(sample, modifiers)
        self._offer(self._hl_anchor)

    def _field_menu(self, sample, pos):
        """Right-click menu of a dilution field: fill down, then the usual text entries."""
        edit = self.dilution.fields[sample].edit
        if sample not in self._highlighted:
            self._hl_set([sample])
            self._hl_anchor = sample
        menu = QMenu(self)
        self._hl_menu_top(menu, sample)
        usual = edit.createStandardContextMenu()
        menu.addActions(usual.actions())
        menu.exec(edit.mapToGlobal(pos))
        usual.deleteLater()

    def _fill_targets(self, sample):
        """Where a fill down takes its dilution from, and the samples it fills.

        Several highlighted rows are filled from the top one; a single row
        fills every shown row below it.

        Args:
            sample (str): The sample that was right-clicked.

        Returns:
            tuple[str, list[str]]: The source and the samples to fill.
        """
        lit = self._hl_ordered()
        if len(lit) > 1:
            return lit[0], lit[1:]
        shown = self._visible_samples()
        return sample, shown[shown.index(sample) + 1:] if sample in shown else []

    def _hl_menu_top(self, menu, sample):
        """Offer to fill the dilution down."""
        if not self.dilution.fields:
            return
        several = len(self._highlighted) > 1
        source, targets = self._fill_targets(sample)
        field = self.dilution.fields[source]
        if field.edit.isModified():
            field.take_typed()
        text = "Fill Down"
        if targets and field.value is not None:
            text += (f" {factor_text(field.value)} to {len(targets)} "
                     f"Sample{'s' if len(targets) != 1 else ''}{'' if several else ' Below'}")
        action = menu.addAction(text)
        action.setEnabled(bool(targets) and field.value is not None)
        action.triggered.connect(lambda: self.fill_down(sample))
        menu.addSeparator()

    def fill_down(self, sample):
        """Copy a dilution to the rows below it, as in a spreadsheet.

        Args:
            sample (str): The sample that was right-clicked.
        """
        source, targets = self._fill_targets(sample)
        value = self.dilution.fields[source].value
        if targets and value is not None:
            self.dilution.set_values(dict.fromkeys(targets, value))

    def _hl_widgets(self):
        """The dilution for all highlighted samples."""
        return [self._typed] if self.dilution.fields else []

    def _hl_build_bar(self):
        """The action bar, with Apply off until a dilution is typed."""
        bar = super()._hl_build_bar()
        self._show_can_apply()
        return bar

    def _show_can_apply(self, *_args):
        """Turn Apply on only while the field holds a dilution."""
        for text in ("Apply", "Apply Dilution"):
            if text in self._hl_buttons:
                self._hl_buttons[text].setEnabled(parse_factor(self._typed.text()) is not None)

    def apply_typed(self):
        """Use the dilution typed in the bar for all highlighted samples."""
        value = parse_factor(self._typed.text())
        if value is None:
            self._typed.setFocus()
            self._typed.selectAll()
            return
        self._typed_own = False
        self.dilution.set_values(dict.fromkeys(self._hl_ordered(), value))


class ShowsDilutions(AppliesDilution):
    """The dilutions in a sample node's dialog, used by that node only.

    The dialog also highlights rows (:class:`RowHighlight`) and provides
    ``counts`` and ``_update_preview()``.
    """

    def _dilution_init(self, places):
        """Prepare a dilution field for each sample.

        Args:
            places (dict[str, SampleDilution] | None): The samples' dilutions;
                no fields are shown without them.
        """
        self.dilution = DilutionColumn(places or {}, self._update_preview, in_node=True)
        self._apply_init()

    def showEvent(self, event):
        """Keep a click on a button from taking the focus.

        Leaving a dilution field updates the preview, which can move the
        button away while it is being pressed, and the click is lost.
        """
        for button in self.findChildren(QPushButton):
            button.setFocusPolicy(Qt.TabFocus)
        super().showEvent(event)

    def _dilution_actions(self):
        """The dilution entry of the action bar and right-click menu."""
        return [("Apply Dilution", self.apply_typed,
                 "Use the typed dilution for the highlighted samples, in this node only")
                ] if self.dilution.fields else []

    def _dilution_text(self, groups):
        """What the dilutions mean for the ticked samples, on lines of their own."""
        return "".join(f"\n{line}" for line in self.dilution.summary(groups, self.counts))


class DilutionList(AppliesDilution, RowHighlight, QWidget):
    """The samples of a main window with their dilutions, which it can store.

    Click, Shift-click and Cmd/Ctrl-click highlight rows; a dilution typed in
    the bar below is then applied to all of them.

    Signals:
        ticked: A sample was ticked or unticked.
    """

    ticked = Signal()

    def __init__(self, window, samples, checkable=False, parent=None):
        """Build the list.

        Args:
            window: Main window owning the samples.
            samples (list[str]): The samples, in order.
            checkable (bool): Whether each sample has a box to tick, ticked at first.
            parent (QWidget | None): The parent widget.
        """
        super().__init__(parent)
        self._window = window
        self.samples = list(samples)
        self._hl_init()
        self.setFocusPolicy(Qt.StrongFocus)
        stored = getattr(window, "sample_dilutions", None) or {}
        places = {}
        for s in self.samples:
            own = normalize_factor(stored[s]) if s in stored else None
            detected = detect_dilution_for_sample(window, s)
            places[s] = SampleDilution(detected if own is None else own, own, detected)
        self.dilution = DilutionColumn(places, lambda: None)
        self.checkboxes = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        rows = QWidget()
        rows.setObjectName("sampleList")
        self._rows_layout = QVBoxLayout(rows)
        self._rows_layout.setContentsMargins(2, 2, 2, 2)
        self._rows_layout.setSpacing(2)
        for s in self.samples:
            self._rows_layout.addWidget(self._row(s, checkable))
        self._rows_layout.addStretch()
        scroll = QScrollArea()
        scroll.setObjectName("sampleScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(rows)
        style_sample_scroll(scroll, rows)
        lay.addWidget(scroll, 1)
        self._apply_init()
        lay.addWidget(self._hl_build_bar())
        self._hl_bar.setStyleSheet(
            self._hl_bar.styleSheet()
            + "QPushButton#sampleAction { min-width:0; padding:4px 9px; }")
        self._hl_refresh()

    def _row(self, sample, checkable):
        """One sample's row."""
        row_w = QWidget()
        row = QHBoxLayout(row_w)
        row.setContentsMargins(12, 2, 4, 2)
        row.setSpacing(6)
        if checkable:
            box = QCheckBox()
            box.setChecked(True)
            box.setStyleSheet(checkbox_style(_theme.palette))
            box.toggled.connect(self.ticked)
            self.checkboxes[sample] = box
            row.addWidget(box)
        name = SampleName(sample)
        row.addWidget(name, 1)
        row.addWidget(self.dilution.fields[sample])
        self._hl_track(sample, row_w, name)
        return row_w

    def _visible_samples(self):
        """Every sample, since the list is never filtered."""
        return self.samples

    def _hl_click(self, sample, modifiers):
        """Highlight, and take the keyboard so Cmd/Ctrl+A and Esc act on the list."""
        self.setFocus()
        super()._hl_click(sample, modifiers)

    def _hl_actions(self):
        """What the action bar and right-click menu can do with the highlighted samples."""
        out = [("Apply", self.apply_typed, "Use the typed dilution for all highlighted samples")]
        if any(f.place.detected is not None for f in self.dilution.fields.values()):
            out.append(("From Names", self.read_names,
                        "Use the dilution each highlighted sample's name says"))
        if self.checkboxes:
            out += [("Include", lambda: self._tick(True), "Tick the highlighted samples"),
                    ("Exclude", lambda: self._tick(False), "Untick the highlighted samples")]
        return out

    def _tick(self, on):
        """Tick or untick the highlighted samples."""
        for s in self._hl_ordered():
            self.checkboxes[s].setChecked(on)

    def read_names(self):
        """Use the dilution the name says for the highlighted samples, where it says one."""
        detected = {s: self.dilution.fields[s].place.detected for s in self._hl_ordered()}
        self.dilution.set_values({s: v for s, v in detected.items() if v is not None})

    def save(self):
        """Store the dilutions in the main window.

        Returns:
            set[str]: The samples whose dilution changed.
        """
        changed = set()
        for sample, value in self.dilution.values().items():
            if value == self.dilution.fields[sample].place.stored:
                continue
            if value is None:
                self._window.sample_dilutions.pop(sample, None)
            else:
                set_sample_dilution(self._window, sample, value)
            changed.add(sample)
        return changed
