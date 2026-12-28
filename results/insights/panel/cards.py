"""The list of cards."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import QLabel

from results.insights.figures.designs import DESIGNS
from results.insights.panel.card import FindingCard
from results.insights.panel.describe import (
    SECTIONS,
    card_key,
    describe_samples,
    section_of,
)
from results.insights.panel.widgets import SectionHeading, discard, log_click
from results.insights.search import FOCUSED_CARD_LIMIT, best_findings
from results.insights.suggestion import NODE_TYPE_META, Suggestion, is_warning, shows_in


class CardsPart:
    """The list of findings: the cards under their headings, and the message when there are none."""

    def visible_suggestions(self) -> list[Suggestion]:
        """Return the cards for the picked plot types, ranked and de-duplicated."""
        if self._filter is None:
            return best_findings(self._found,
                                 FOCUSED_CARD_LIMIT if self._focus else None)
        wanted = [s for s in self._found if shows_in(s, self._filter)]
        return best_findings(wanted, FOCUSED_CARD_LIMIT)

    def _render(self, searching: bool = False, force: bool = False):
        """Show the findings for the current filter, under their section headings.

        While a search is still delivering findings and the pointer is over
        the list, new findings are held back behind a bar instead of moving
        the cards the user is about to click.

        Args:
            searching: Whether detectors are still running.
            force: Redraw now even if the pointer is over the list.
        """
        self._suggestions = self.visible_suggestions()
        self._update_chip_counts()
        n = len(self._suggestions)
        busy = searching or self._worker is not None
        about = f" about {self._focus}" if self._focus else ""
        if busy:
            self._count_lbl.setText(f"Searching… {n} finding{'s' if n != 1 else ''}{about} so far")
        else:
            self._count_lbl.setText(f"{n} finding{'s' if n != 1 else ''}{about}" if n
                                    else f"No findings{about}")
        if not force and self._cards and self._pointer_over_list():
            shown = set(self._cards)
            new = sum(1 for s in self._suggestions if card_key(s) not in shown)
            if new:
                self._held = True
                self._new_bar.setText(f"Show {new} new finding{'s' if new != 1 else ''}")
                self._new_bar.setVisible(True)
                return
        self._apply_render(busy)

    def _apply_render(self, busy: bool = False):
        """Lay out the current findings, keeping cards that are already shown."""
        self._held = False
        self._new_bar.setVisible(False)
        if self._suggestions:
            self._rebuild_cards()
        else:
            self._clear_cards()
            if not busy:
                self._show_empty()
            else:
                self._show_placeholder("Searching every sample and element. Findings appear "
                                       "here as each check finishes.")

    def _release_held(self):
        """Show findings that were held back while the pointer was over the list."""
        self._apply_render(self._worker is not None)

    def _pointer_over_list(self) -> bool:
        """Whether the mouse is over the list of findings."""
        try:
            return self._scroll.viewport().underMouse()
        except RuntimeError:
            return False

    def eventFilter(self, watched, event):
        """Show held-back findings once the pointer leaves the list."""
        if event.type() == QEvent.Leave and self._held:
            QTimer.singleShot(150, lambda: self._held and not self._pointer_over_list()
                              and self._release_held())
        return super().eventFilter(watched, event)

    def _new_bar_clicked(self):
        """Show the findings that were held back, and log the click."""
        log_click("Insights: showed new findings")
        self._release_held()

    def _rebuild_cards(self):
        """Lay out section headings and cards, reusing the cards already on screen.

        A reused card keeps its open details and its place under the pointer;
        only headings are recreated, and cards for findings that are no longer
        shown are deleted.
        """
        wanted = {card_key(s) for s in self._suggestions}
        self._empty_list(keep={card for key, card in self._cards.items() if key in wanted})
        self._cards = {key: card for key, card in self._cards.items() if key in wanted}
        by_section: dict[str, list[Suggestion]] = {}
        placed: set = set()
        for s in self._suggestions:
            if card_key(s) in placed:
                continue
            placed.add(card_key(s))
            by_section.setdefault(section_of(s.category), []).append(s)
        for title, _cats in SECTIONS:
            items = by_section.get(title)
            if not items:
                continue
            folded = title in self._folded
            heading = SectionHeading(title, len(items), any(map(is_warning, items)), folded)
            heading.clicked.connect(lambda hide, name=title: self._fold(name, hide))
            self._lay(heading)
            for s in items:
                key = card_key(s)
                card = self._cards.get(key)
                if card is None:
                    has_figure = ((s.explain_key or s.category) in DESIGNS
                                  or s.category in DESIGNS)
                    card = FindingCard(s, on_add=self._add_suggestion,
                                       samples_text=self._card_source(s),
                                       on_figure=self._add_figure if has_figure else None,
                                       on_cluster=self._add_clustering)
                    self._cards[key] = card
                self._lay(card)
                card.setVisible(not folded)

    def _lay(self, widget):
        """Put a widget at the end of the list."""
        self._card_layout.insertWidget(self._card_layout.count() - 1, widget)
        self._listed.append(widget)

    def _empty_list(self, keep=()):
        """Take every widget out of the list, and delete those that are not kept.

        The widgets are remembered in ``_listed``: an item that is read from
        the layout stays alive in Python, and Qt then never again asks a card
        that is put back how high it has to be, so that its details are cut.

        Args:
            keep: Cards that are put back.
        """
        for widget in self._listed:
            self._card_layout.removeWidget(widget)
            if widget not in keep:
                discard(widget)
        self._listed = []

    def _fold(self, title: str, hide: bool):
        """Hide the cards under a heading, or show them again; new findings follow it.

        Args:
            title: The heading.
            hide: Whether they are hidden.
        """
        log_click(f"Insights: {'folded' if hide else 'opened'} {title}")
        (self._folded.add if hide else self._folded.discard)(title)
        for card in self._cards.values():
            if section_of(card.finding.category) == title:
                card.setVisible(not hide)

    def _card_source(self, s: Suggestion) -> str:
        """The card's line saying which samples, and which node, a finding comes from."""
        text = describe_samples(s, self._scope)
        scope = self._scope
        if scope is not None and scope.origin == "node":
            where = (f"Node {scope.node_number}" if self._direct_node(s) is not None
                     else f"Node {scope.node_number}, its replicates apart")
            return f"{where} · {text}" if text else where
        return text

    def _empty_message(self) -> str:
        """Explain why there are no cards, and what to do about it.

        Returns:
            A short message for the empty list.
        """
        scope = self._scope
        if scope is not None and scope.clusters and not scope.sample_names:
            return (f"Run a clustering in node {scope.node_number}, or choose another node, to "
                    "start.")
        if scope is not None and scope.origin == "node" and not scope.sample_names:
            return (f"Check a sample in node {scope.node_number}, or choose another node, to "
                    "start.")
        if scope is None or not scope.sample_names:
            return ("Load a sample to start. Insights searches every sample and element on "
                    "its own.")
        if scope.total_particles < 5:
            return f"Only {scope.total_particles} particles are loaded, too few to search."
        if self._filter is not None:
            return (f"Nothing to show as a {NODE_TYPE_META[self._filter].lower()} plot. "
                    "Choose All plot types to see every finding.")
        if self._focus:
            return (f"Nothing stands out about {self._focus}. Choose All elements to search "
                    "everything.")
        return "Nothing stands out yet. Load more samples to compare."

    def _show_empty(self):
        """Show the empty-state message in place of the cards."""
        self._show_placeholder(self._empty_message())

    def _show_placeholder(self, text: str):
        """Put a short message where the cards would go.

        Args:
            text: Message to display.
        """
        lbl = QLabel(text)
        lbl.setObjectName("iPlaceholder")
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setWordWrap(True)
        self._lay(lbl)

    def _clear_cards(self):
        """Remove every card and heading, leaving the trailing stretch in place."""
        self._cards.clear()
        self._empty_list()
