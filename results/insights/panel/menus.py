"""The menus of the panel: the node, the kind of plot and the element."""

from __future__ import annotations

import logging

from PySide6.QtCore import QSettings, QTimer

from results.insights.canvas_nodes import (
    CLUSTER_TYPES,
    checked_samples,
    cluster_count,
    numbered_selectors,
)
from results.insights.panel.widgets import exclusive_group, log_click
from results.insights.search import FOCUSED_CARD_LIMIT, analysers_for, best_findings
from results.insights.suggestion import NODE_TYPE_META, shows_in

_itk_log = logging.getLogger("IsotopeTrack.results.insights")


_FILTER_KEY = "insights/plot_filter"


def load_filter() -> str | None:
    """Read the plot type the user last chose to show, or ``None`` for all."""
    try:
        raw = QSettings("IsotopeTrack", "IsotopeTrack").value(_FILTER_KEY, "")
    except Exception:
        return None
    raw = str(raw or "")
    return raw if raw in NODE_TYPE_META else None


def _save_filter(node_type: str | None) -> None:
    """Remember which plot type the user chose to show."""
    try:
        QSettings("IsotopeTrack", "IsotopeTrack").setValue(_FILTER_KEY, node_type or "")
    except Exception:
        _itk_log.debug("[Insights] could not save the plot type filter")


class MenusPart:
    """Which node, plot type and element the panel searches or shows, each with its menu."""

    def _update_types_label(self):
        """Say on the plot types button what is being shown."""
        if self._filter is None:
            text = "Showing: all plot types  ▾"
        else:
            text = f"Showing: {NODE_TYPE_META[self._filter].lower()}  ▾"
        self._types_btn.setText(text)

    def _sync_filter_actions(self):
        """Tick the menu item matching the current filter."""
        self._all_action.setChecked(self._filter is None)
        for key, action in self._type_actions.items():
            action.setChecked(key == self._filter)
        self._update_types_label()

    def _fill_focus_menu(self, symbols: list[str]):
        """List the elements that can be searched around, and mark the current one."""
        self._focus_symbols = list(symbols)
        self._focus_menu.clear()
        group = exclusive_group(self._focus_menu)
        every = self._focus_menu.addAction("All elements")
        every.setCheckable(True)
        every.setChecked(not self._focus)
        group.addAction(every)
        every.triggered.connect(lambda: self._pick_focus(""))
        if symbols:
            self._focus_menu.addSeparator()
        for symbol in symbols:
            action = self._focus_menu.addAction(symbol)
            action.setCheckable(True)
            action.setChecked(symbol == self._focus)
            group.addAction(action)
            action.triggered.connect(lambda _checked=False, sym=symbol: self._pick_focus(sym))
        self._focus_btn.setText(f"Element: {self._focus or 'all'}  ▾")

    def current_focus(self) -> str:
        """Return the element symbol being searched around, or an empty string."""
        return self._focus

    def set_focus(self, symbol: str):
        """Search around one element, or every element when *symbol* is empty.

        Every detector runs again looking only for findings that name the
        element, with their usual limits on how many to keep lifted, so all
        its correlations, isotope ratios, fixed ratios, companions and
        differences between groups are listed.

        Args:
            symbol: Element symbol such as ``"Fe"``, or ``""`` for all.
        """
        symbol = symbol if symbol in self._focus_symbols else ""
        if symbol == self._focus:
            return
        self._focus = symbol
        self._fill_focus_menu(self._focus_symbols)
        self.scan(force=True)

    def current_filter(self) -> str | None:
        """Return the plot type being shown, or ``None`` for all of them."""
        return self._filter

    def _set_filter(self, node_type: str | None):
        """Show one plot type, or all of them.

        The search always covers every plot type, so changing what is shown
        never starts or stops a search.

        Args:
            node_type: The plot type to show, or ``None`` for all.
        """
        self._filter = node_type if node_type in NODE_TYPE_META else None
        _save_filter(self._filter)
        self._sync_filter_actions()
        self._held = False
        self._new_bar.setVisible(False)
        self._render(force=True)

    def _pick_filter(self, node_type: str | None):
        """Show the plot type picked from the menu, and log the choice."""
        name = NODE_TYPE_META.get(node_type, "All plot types") if node_type else "All plot types"
        log_click(f"Insights: showing {name}", {"node_type": node_type or "all"})
        self._set_filter(node_type)

    def _node_entries(self) -> tuple:
        """``(number, title, size)`` of every numbered node on the canvas.

        *size* is the checked samples of a selector, or the clusters of a
        Clustering node (0 before it has clustered its input).
        """
        out = []
        for n in numbered_selectors(self._scene):
            if n.node_type in CLUSTER_TYPES:
                out.append((n.insights_number, "Clustering", cluster_count(n)))
            else:
                out.append((n.insights_number, "Multi-Sample" if n.node_type == "multiple_sample_selector"
                            else "Single Sample", len(checked_samples(n))))
        return tuple(out)

    def _sync_nodes(self) -> bool:
        """Follow the numbered nodes on the canvas; return whether the searched node changed.

        Until the user picks a node, every node is searched ("All"), also
        after a node is added. A picked node that is removed hands back to "All".
        """
        entries = self._node_entries()
        numbers = [e[0] for e in entries]
        before = self._node_number
        if self._node_number and self._node_number not in numbers:
            self._node_auto = True
        if self._node_auto:
            self._node_number = 0
        if entries != self._node_list or before != self._node_number:
            self._node_list = entries
            self._fill_node_menu()
        return before != self._node_number

    def _fill_node_menu(self):
        """List "All" (every loaded sample) and every numbered node.

        The menu is not rebuilt while it is open, which would delete the
        action under the pointer; it is rebuilt as soon as it closes.
        """
        if self._node_menu.isVisible():
            self._node_menu_stale = True
            self._node_btn.setText(f"Node: {self._node_number or 'all'}  ▾")
            return
        self._node_menu_stale = False
        self._node_menu.clear()
        group = exclusive_group(self._node_menu)
        every = self._node_menu.addAction("All")
        every.setCheckable(True)
        every.setChecked(not self._node_number)
        group.addAction(every)
        every.triggered.connect(lambda: self._pick_node(0))
        if self._node_list:
            self._node_menu.addSeparator()
        for number, title, n in self._node_list:
            what = (f"{n} cluster{'s' if n != 1 else ''}" if title == "Clustering"
                    else f"{n} sample{'s' if n != 1 else ''} checked")
            action = self._node_menu.addAction(f"{number} · {title} ({what})")
            action.setCheckable(True)
            action.setChecked(number == self._node_number)
            group.addAction(action)
            action.triggered.connect(lambda _checked=False, k=number: self._pick_node(k))
        self._node_btn.setText(f"Node: {self._node_number or 'all'}  ▾")
        self._node_btn.setVisible(bool(self._node_list))

    def _refill_node_menu_later(self):
        """Rebuild the node menu once it has closed, if nodes changed while it was open."""
        if self._node_menu_stale:
            QTimer.singleShot(0, self._fill_node_menu)

    def current_node(self) -> int:
        """Return the number of the node searched, or 0 when searching across all of them."""
        return self._node_number

    def set_node(self, number: int):
        """Search one numbered selector node, or every one when *number* is 0.

        Args:
            number: A number shown on a Single or Multi-Sample node, or 0.
        """
        self._node_auto = False
        self._node_number = number if number in {e[0] for e in self._node_entries()} else 0
        self._node_list = self._node_entries()
        self._fill_node_menu()
        self.scan(force=True)

    def _pick_node(self, number: int):
        """Search the node picked from the menu, and log the choice."""
        log_click(f"Insights: searching node {number}" if number
                  else "Insights: searching all selector nodes", {"node": number})
        self.set_node(number)

    def _pick_focus(self, symbol: str):
        """Search around the element picked from the menu, and log the choice."""
        log_click(f"Insights: searching around {symbol}" if symbol
                  else "Insights: searching all elements", {"element": symbol or "all"})
        self.set_focus(symbol)

    def _update_chip_counts(self):
        """Write how many findings each plot type has into the menu.

        Once the search is over, plot types with nothing to show are greyed
        out, so picking one never leads to an empty list.
        """
        finished = self._worker is None and self._scope is not None and bool(self._ran)
        total = len(best_findings(self._found, FOCUSED_CARD_LIMIT if self._focus else None))
        self._all_action.setText(f"All plot types  ({total})" if self._ran else "All plot types")
        for key, action in self._type_actions.items():
            label = NODE_TYPE_META[key]
            searched = set(analysers_for({key})) <= self._ran and self._scope is not None
            if not searched:
                action.setText(label)
                action.setEnabled(True)
                continue
            count = len(best_findings(
                [s for s in self._found if shows_in(s, key)], FOCUSED_CARD_LIMIT))
            action.setText(f"{label}  ({count})" if count else f"{label}  (none)")
            action.setEnabled(bool(count) or not finished or key == self._filter)
