"""What is drawn of the nodes that choose samples."""

from collections import Counter

from core.sample_names import without_time
from results.canvas.node_card import (
    CardText,
    HoverCardMixin,
    count_text,
    different_parts,
    isotope_names,
    particles_in,
)
from results.canvas.node_item import NodeItem, StatusNodeMixin
from results.canvas.samples import available_samples, main_windows, window_label
from results.canvas.style import DS
from results.figure_builder.core.ordering import natural_key
from results.insights.canvas_nodes import checked_samples
from results.insights.replicates import auto_group_map, replicate_root


def runs_together(names):
    """The different part of the names, repeats as one: ``["30A(1)", "30A(2)", "31A"]`` is ``["30A ×2", "31A"]``.

    Args:
        names (Iterable[str]): The names of samples.
    """
    roots = auto_group_map(names)
    times = Counter(roots.get(name, name) for name in names)
    order = sorted(times, key=natural_key)
    return [f"{short} ×{times[root]}" if times[root] > 1 else short
            for root, short in zip(order, different_parts(order))]


def gone_text(item):
    """What the card says when a sample, or every isotope, of the node is no longer in the project, or an empty text.

    Args:
        item (NodeItem): A Single or Multi-Sample node on the canvas.
    """
    used, there = item.samples_used(), available_samples(item.parent_window, item.workflow_node)
    gone = sorted(set(used or ()) - set(there)) if there is not None else []
    node = item.workflow_node
    if not gone and node.selected_isotopes and not node.isotopes_left():
        gone = isotope_names(node.selected_isotopes)
    return f"Gone from the project: {', '.join(gone)}" if gone else ""


class SampleSelectorNodeItem(HoverCardMixin, NodeItem, StatusNodeMixin):
    """Single beaker icon."""
    CARD_COLOR = "#6366F1"

    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.parent_window = pw
        wf.configuration_changed.connect(self.update)
        wf.configuration_changed.connect(self._trigger)
        self._start_card()

    def paint(self, painter, option, widget=None):
        wf = self.workflow_node
        badge, bc = "", None
        if wf.selected_sample or (wf.sum_replicates and wf.replicate_samples):
            badge, bc = "✓", DS.SUCCESS
        elif wf.input_data:
            badge, bc = "⟳", DS.PURPLE
        else:
            badge, bc = "!", DS.ERROR

        if self._is_calc_busy():
            badge, bc = "⏳", DS.WARNING

        self.paint_icon_node(
            painter, ("#6366F1", "#4338CA"),
            "fa6s.flask", "Sample",
            badge, bc,
        )
        self.paint_number_badge(painter, getattr(wf, "insights_number", 0))

    def _trigger(self):
        """Run the node calculation in a background thread on (re)configure."""
        self._run_calculation_async()

    def configure_node(self):
        if self.parent_window:
            self.workflow_node.configure(self.parent_window)
            self.refresh_attention()

    def samples_used(self):
        """Samples whose results this node shows.

        Returns:
            set | None: Sample names, or None when it takes them from a batch.
        """
        wf = self.workflow_node
        if wf.batch_particle_data is not None:
            return None
        if wf.sum_replicates and wf.replicate_samples:
            return set(wf.replicate_samples)
        return {wf.selected_sample} if wf.selected_sample else set()

    def needs_attention(self):
        """Pulse when the node's sample (or one of its replicates) is gone from the project.

        A node with no sample yet does not pulse: it reads the newest data
        as soon as it is set up.

        Returns:
            bool: Whether the node should be opened.
        """
        wf = self.workflow_node
        if not (wf.selected_sample or (wf.sum_replicates and wf.replicate_samples)):
            return False
        available = available_samples(self.parent_window, wf)
        if available is None:
            return False
        wanted = list(wf.replicate_samples) if (wf.sum_replicates and wf.replicate_samples) \
            else [wf.selected_sample]
        return any(s not in available for s in wanted)

    def card_text(self):
        """The sample, how many particles it has, and the isotopes that are sent on."""
        wf = self.workflow_node
        if not (wf.selected_sample or (wf.sum_replicates and wf.replicate_samples)):
            return CardText("Single Sample", "", ["No sample yet"])
        together = list(wf.replicate_samples or []) if wf.sum_replicates else []
        names = together or [wf.selected_sample]
        found = particles_in(self.parent_window, names)
        name = replicate_root(names[0]) if len(names) > 1 else names[0]
        return CardText("Single Sample", count_text(len(names), "run") if together else "",
                        [[without_time(name)], count_text(found, "particle") if found else "",
                         isotope_names(wf.isotopes_left())], gone_text(self))


class MultipleSampleSelectorNodeItem(HoverCardMixin, NodeItem, StatusNodeMixin):
    CARD_COLOR = "#8B5CF6"

    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.parent_window = pw
        wf.configuration_changed.connect(self.update)
        wf.configuration_changed.connect(self._trigger)
        self._start_card()

    def paint(self, painter, option, widget=None):
        wf = self.workflow_node
        badge, bc = "", None
        if wf.selected_samples:
            badge, bc = "✓", DS.SUCCESS
        elif wf.input_data:
            badge, bc = "⟳", DS.PURPLE
        else:
            badge, bc = "!", DS.ERROR
        if self._is_calc_busy():
            badge, bc = "⏳", DS.WARNING
        self.paint_icon_node(
            painter, ("#8B5CF6", "#6D28D9"),
            "fa6s.flask-vial", "Multi-Sample",
            badge, bc,
        )
        self.paint_number_badge(painter, getattr(wf, "insights_number", 0))

    def _trigger(self):
        """Run the node calculation in a background thread on (re)configure."""
        self._run_calculation_async()

    def configure_node(self):
        if self.parent_window:
            self.workflow_node.configure(self.parent_window)
            self.acknowledge_attention()
            self.refresh_attention()

    def acknowledge_attention(self):
        """Remember the samples the user has seen in the node's dialog."""
        self._known_samples = available_samples(self.parent_window, self.workflow_node)

    def samples_used(self):
        """Samples whose results this node shows.

        Returns:
            set | None: Sample names, or None when it takes them from a batch.
        """
        wf = self.workflow_node
        if wf.batch_particle_data is not None:
            return None
        return set(wf.selected_samples or [])

    def needs_attention(self):
        """Pulse when one of the node's samples is gone or new samples arrived.

        A node with no samples yet does not pulse: it lists every sample as
        soon as it is opened.

        Returns:
            bool: Whether the node should be opened.
        """
        wf = self.workflow_node
        if not wf.selected_samples:
            return False
        available = available_samples(self.parent_window, wf)
        if available is None:
            return False
        if getattr(self, '_known_samples', None) is None:
            self._known_samples = available
        if any(s not in available for s in wf.selected_samples):
            return True
        return bool(available - self._known_samples)

    def card_text(self):
        """How many groups or samples there are, their names, their particles, and the isotopes that are sent on."""
        wf = self.workflow_node
        names = checked_samples(wf)
        if not names:
            return CardText("Multi-Sample", "", ["No samples yet"])
        config = getattr(wf, "sample_config", None) or {}
        groups = {}
        for name in names:
            group = str((config.get(name) or {}).get("sum_group") or "").strip()
            groups.setdefault(group or name, []).append(name)
        together = any(len(members) > 1 for members in groups.values())
        found = particles_in(self.parent_window, names)
        said = [count_text(len(names), "run")] if together else []
        if found:
            said.append(count_text(found, "particle"))
        return CardText("Multi-Sample", count_text(len(groups), "group" if together else "sample"),
                        [different_parts(groups) if together else runs_together(groups), " · ".join(said),
                         isotope_names(wf.isotopes_left())],
                        gone_text(self))


class BatchSampleSelectorNodeItem(HoverCardMixin, NodeItem, StatusNodeMixin):
    """Globe / multi-window icon."""
    CARD_COLOR = "#14B8A6"

    def __init__(self, wf, pw=None):
        super().__init__(wf)
        self.parent_window = pw
        wf.configuration_changed.connect(self.update)
        wf.configuration_changed.connect(self._trigger)
        self._start_card()

    def paint(self, painter, option, widget=None):
        wf = self.workflow_node
        badge, bc = "", None
        if wf.has_data():
            badge, bc = "✓", DS.SUCCESS
        else:
            badge, bc = "!", DS.ERROR
        self.paint_icon_node(
            painter, ("#14B8A6", "#0F766E"),
            "fa6s.window-restore", "Batch",
            badge, bc,
        )

    def _trigger(self):
        s = self.scene()
        if s:
            for lk in s.workflow_links:
                if lk.source_node == self.workflow_node:
                    s.send_over(lk)

    def configure_node(self):
        if self.parent_window:
            self.workflow_node.configure(self.parent_window)
            self.acknowledge_attention()
            self.refresh_attention()

    def acknowledge_attention(self):
        """Remember the windows that were open when the user last opened the node."""
        self._known_windows = {id(w) for w in main_windows()}

    def samples_used(self):
        """A batch gathers every sample of its windows, so it always updates.

        Returns:
            None: Always.
        """
        return None

    def needs_attention(self):
        """Pulse when a window has been opened since the batch was last opened.

        An empty batch does not pulse: it lists every window when opened.

        Returns:
            bool: Whether the node should be opened.
        """
        if not self.workflow_node.has_data():
            return False
        if getattr(self, '_known_windows', None) is None:
            self.acknowledge_attention()
            return False
        return any(id(w) not in self._known_windows for w in main_windows())

    def card_text(self):
        """The windows that are put together, and how many samples they have."""
        wf = self.workflow_node
        if not wf.has_data():
            return CardText("Batch Windows", "", ["No windows yet"])
        kept = wf.kept_parts()
        names = [window_label(window) for window in wf.selected_windows]
        samples = (sum(len(getattr(window, "sample_particle_data", None) or ()) for window in wf.selected_windows)
                   + sum(len(part.get("names") or ()) for part in kept.values()))
        return CardText("Batch Windows", count_text(len(names) + len(kept), "window"),
                        [[*names, *kept], count_text(samples, "sample")])
