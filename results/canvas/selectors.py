"""The nodes that choose samples and isotopes, and the Temp Node."""

import weakref
from collections import Counter

import numpy as np
from PySide6.QtWidgets import QDialog

from core.model import ParticleTable, isotopes_of
from results.canvas.actions import log_action
from results.canvas.node import WorkflowNode
from results.canvas.node_item import warn_before_changes
from results.canvas.sample_dialog import SampleSelectorDialog
from results.canvas.samples import (
    concentration_meta_of,
    sample_dilutions_for,
    sample_particle_counts,
)
from results.canvas.samples_dialog import MultipleSampleSelectorDialog
from results.particle_reader import (
    join_particles,
    keep_isotopes,
    particle_values,
    split_by_sample,
    take_particles,
    with_values,
)
from utils.dilution import combined_meta
from utils.garbage import no_garbage_collection
from widget.windows import release_window


class SharesParticles:
    """Lets a sample node send the same particles to every node it feeds.

    Filtering makes a copy of every particle. Without sharing, each figure
    connected to the node triggered the same work and kept its own copy.
    """

    _shared = None
    """What was sent last: a weak reference to it, its key and its sources."""

    def _share_particles(self, key, sources, collect):
        """The node's particles, worked out only when something changed.

        They are worked out again when the selection differs, or when the
        particles of a source were replaced (new detection, new batch, project
        load, calibration, mass fractions).

        Args:
            key (tuple): The node's selection.
            sources (list): The particles to read, a table per sample.
            collect (callable): Works the particles out.

        Returns:
            ParticleTable: The particles.
        """
        if self._shared is not None:
            remembered, old_key, old_sources = self._shared
            shared = remembered()
            if (shared is not None and old_key == key
                    and all(a is b for a, b in zip(old_sources, sources))):
                return shared
        with no_garbage_collection():
            shared = collect()
        node = weakref.ref(self)

        def forget(freed):
            """Let go of the sources once no figure uses the particles."""
            me = node()
            if me is not None and me._shared is not None and me._shared[0] is freed:
                me._shared = None

        self._shared = weakref.ref(shared, forget), key, sources
        return shared

    def _particle_sources(self, samples):
        """The particle lists that hold *samples*: the batch, or one list each."""
        if self.batch_particle_data is not None:
            return [self.batch_particle_data]
        held = getattr(self.parent_window, 'sample_particle_data', None) or {}
        return [held.get(s) or NO_PARTICLES for s in samples]

    def isotopes_left(self):
        """The chosen isotopes without those that were taken out of the project since.

        A removed isotope stays in the settings of the node, so that it is
        back as soon as the project has it again, such as after an undo.

        Returns:
            list[dict]: Those that the node sends on.
        """
        there = (self.batch_available_isotopes if self.batch_particle_data is not None
                 else getattr(self.parent_window, "selected_isotopes", None))
        if not there:
            return list(self.selected_isotopes)
        names = {isotope.name for isotope in isotopes_of(there)}
        return [isotope for isotope in self.selected_isotopes if isotope["label"] in names]

    def _filter(self, particles):
        """The particles holding a chosen isotope, with only those isotopes.

        Values of 0 or less and NaN are left out. Without chosen isotopes the
        particles are returned as they are.

        Args:
            particles (ParticleTable): The particles to filter.

        Returns:
            ParticleTable: The kept particles, in the same order.
        """
        if not self.selected_isotopes:
            return particles
        return keep_isotopes(particles, [i['label'] for i in self.isotopes_left()],
                             above_zero=True)


class OwnDilutions:
    """Lets a sample node use other dilutions than the samples' own.

    The dilution of a sample is set in Tools → Dilution Factor or when
    exporting, and every node uses it. A node can be given another one, which
    changes nothing outside the node and is kept until the sample's own
    dilution is changed.

    Attributes:
        own_dilutions (dict[str, list[float]]): Sample to the node's dilution
            and the sample's own dilution at that time.
    """

    def _concentration_meta(self, sample):
        """A listed sample's volume and the dilution this node uses for it."""
        meta = ((self.batch_concentration_meta or {}).get(sample)
                if self.batch_particle_data is not None
                else concentration_meta_of(self.parent_window, sample))
        own = self.own_dilutions.get(sample)
        if not meta or own is None:
            return meta
        value, replaced = own
        if meta.get('dilution_factor', 1.0) == replaced:
            return {**meta, 'dilution_factor': value}
        if meta.get('te_available'):
            self.own_dilutions.pop(sample, None)
        return meta


NO_PARTICLES = ParticleTable.from_dicts([])
"""Stands for a sample without particles."""


class SampleSelectorNode(SharesParticles, OwnDilutions, WorkflowNode):
    def __init__(self, parent_window=None):
        super().__init__("Single Sample", "sample_selector")
        self.parent_window = parent_window
        self._has_input = True
        self._has_output = True
        self.input_channels = ["input"]
        self.output_channels = ["output"]
        self.selected_sample = None
        self.selected_isotopes = []
        self.sum_replicates = False
        self.replicate_samples = []
        self.own_dilutions = {}
        self.insights_number = 0
        self.input_data = None
        self.batch_samples = None
        self.batch_particle_data = None
        self.batch_sample_data = None
        self.batch_available_isotopes = None
        self.batch_concentration_meta = None
        self.batch_mean_signal = None

    def process_data(self, input_data):
        self.input_data = input_data
        if input_data:
            dt = input_data.get('type', 'unknown')
            if dt == 'batch_sample_list':
                self.batch_samples = input_data.get('sample_names', [])
                self.batch_particle_data = input_data.get('particle_data', [])
                self.batch_sample_data = input_data.get('data', {})
                self.batch_available_isotopes = input_data.get('available_isotopes', {})
                self.batch_concentration_meta = input_data.get('concentration_meta', {})
                self.batch_mean_signal = input_data.get('mean_signal', {})

    def _member_means(self, sample):
        """Mean signal of each isotope of one source sample, from the batch or the main window."""
        source = (self.batch_mean_signal if self.batch_particle_data is not None
                  else getattr(self.parent_window, 'sample_mean_signal', None))
        return dict((source or {}).get(sample) or {})

    def get_output_data(self):
        if self.input_data and self.input_data.get('type') != 'batch_sample_list':
            return self.input_data
        if not self.selected_sample and not (self.sum_replicates and self.replicate_samples):
            return None
        members = (self.replicate_samples
                   if self.sum_replicates and self.replicate_samples
                   else [self.selected_sample])
        total = self._count_particles(members)
        if self.selected_isotopes:
            filtered = self._share_particles(
                (tuple(i['label'] for i in self.isotopes_left()), tuple(members),
                 bool(self.sum_replicates)),
                self._particle_sources(members),
                lambda: self._filter(self._get_particles()))
        else:
            filtered = self._get_particles()
        name = (f"Summed: {', '.join(self.replicate_samples)}"
                if self.sum_replicates and self.replicate_samples
                else self.selected_sample)
        all_dt = {}
        sd = self._sample_data()
        if sd:
            for k, v in sd.items():
                if isinstance(v, dict):
                    all_dt[k] = v
        conc_meta = combined_meta([self._concentration_meta(m) for m in members])
        mean_signal = {m: self._member_means(m) for m in members}
        return {
            'type': 'sample_data', 'sample_name': name,
            'data_types': all_dt, 'data': sd,
            'particle_data': filtered, 'selected_isotopes': self.isotopes_left(),
            'total_particles': total, 'filtered_particles': len(filtered),
            'sum_replicates': self.sum_replicates,
            'replicate_samples': self.replicate_samples,
            'concentration_meta': {name: conc_meta},
            'mean_signal': mean_signal,
            'parent_window': self.parent_window,
        }

    def _count_particles(self, members):
        """Particles of the chosen samples before the isotope filter."""
        sources = self._particle_sources(members)
        if self.batch_particle_data is None:
            return sum(map(len, sources))
        wanted = set(members)
        return sum(s in wanted for s in particle_values(sources[0], 'source_sample'))

    def _get_particles(self):
        if self.batch_particle_data is not None:
            key = self.replicate_samples if (self.sum_replicates and self.replicate_samples) else [self.selected_sample]
            wanted = set(key)
            return take_particles(self.batch_particle_data, np.flatnonzero(
                [s in wanted for s in particle_values(self.batch_particle_data, 'source_sample')]))
        if not hasattr(self.parent_window, 'sample_particle_data'):
            return None
        if not self.sum_replicates or not self.replicate_samples:
            return self.parent_window.sample_particle_data.get(self.selected_sample, [])
        held = self._particle_sources(self.replicate_samples)
        return join_particles([
            with_values(mine, {name: particle_values(mine, name, s)
                               for name in ('source_sample', 'original_sample')})
            for s, mine in zip(self.replicate_samples, held)])

    def _sample_data(self):
        if self.batch_sample_data:
            return self.batch_sample_data.get(self.selected_sample)
        if not self.parent_window or not self.selected_sample:
            return None
        if hasattr(self.parent_window, 'data_by_sample'):
            return self.parent_window.data_by_sample.get(self.selected_sample)
        return None

    def configure(self, parent_window):
        """Open the dialog; arrow steps apply at once and Cancel restores the starting selection."""
        samples = (self.batch_samples if self.batch_samples
                   else list(getattr(parent_window, 'sample_to_folder_map', {}).keys()))
        before = (self.selected_sample, list(self.selected_isotopes), self.sum_replicates,
                  list(self.replicate_samples))
        live = {'warned': False, 'applied': False}

        def on_step(dlg):
            """Apply the sample the arrows moved to, so connected plots update."""
            if not live['warned']:
                if not warn_before_changes(dlg, self):
                    return False
                live['warned'] = True
            if self._apply_selection(dlg.get_selection()) is False:
                return False
            live['applied'] = True
            return True

        dlg = SampleSelectorDialog(
            parent_window, samples, self.selected_sample,
            self.isotopes_left(), self.sum_replicates, self.replicate_samples,
            counts=sample_particle_counts(parent_window, samples, self.batch_particle_data),
            on_step=on_step,
            dilutions=sample_dilutions_for(self, samples))
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            if not live['warned'] and not warn_before_changes(parent_window, self):
                self._restore(before, live['applied'])
                return False
            before_own, self.own_dilutions = self.own_dilutions, dlg.dilution.own()
            if self._apply_selection(dlg.get_selection()):
                return True
            self.own_dilutions = before_own
            self._restore(before, live['applied'])
            return False
        self._restore(before, live['applied'])
        return False

    def _restore(self, before, applied):
        """Put back the selection the dialog started from, after live steps were applied."""
        if not applied:
            return
        (self.selected_sample, self.selected_isotopes, self.sum_replicates,
         self.replicate_samples) = before
        self.configuration_changed.emit()

    def _apply_selection(self, selection):
        """Store a dialog selection on the node and tell the connected nodes.

        Args:
            selection (tuple): ``(sample, isotopes, summed)`` from the dialog.

        Returns:
            bool: True when applied, False when nothing was selected.
        """
        sample, isotopes, sr = selection
        if not sample:
            return False
        if sr and isinstance(sample, list):
            self.replicate_samples = sample
            self.selected_sample = sample[0] if sample else None
            self.sum_replicates = True
        else:
            self.selected_sample = sample
            self.replicate_samples = []
            self.sum_replicates = False
        self.selected_isotopes = isotopes
        self.configuration_changed.emit()
        log_action('SAMPLE_SELECT',
                       f'Canvas node configured: {self.selected_sample}',
                       {'node': 'SampleSelector',
                        'sample': self.selected_sample,
                        'sum_replicates': self.sum_replicates,
                        'isotope_count': len(isotopes)})
        return True


class MultipleSampleSelectorNode(SharesParticles, OwnDilutions, WorkflowNode):
    def __init__(self, parent_window=None):
        super().__init__("Multi-Sample", "multiple_sample_selector")
        self.parent_window = parent_window
        self._has_input = True
        self._has_output = True
        self.input_channels = ["input"]
        self.output_channels = ["output"]
        self.selected_samples = []
        self.sample_config = {}
        self.own_dilutions = {}
        self.selected_isotopes = []
        self.sum_replicates = False
        self.insights_number = 0
        self.input_data = None
        self.batch_samples = None
        self.batch_particle_data = None
        self.batch_sample_data = None
        self.batch_available_isotopes = None
        self.batch_concentration_meta = None
        self.batch_mean_signal = None

    def process_data(self, input_data):
        self.input_data = input_data
        if input_data:
            dt = input_data.get('type', 'unknown')
            if dt == 'batch_sample_list':
                self.batch_samples = input_data.get('sample_names', [])
                self.batch_particle_data = input_data.get('particle_data', [])
                self.batch_sample_data = input_data.get('data', {})
                self.batch_available_isotopes = input_data.get('available_isotopes', {})
                self.batch_concentration_meta = input_data.get('concentration_meta', {})
                self.batch_mean_signal = input_data.get('mean_signal', {})

    def _member_means(self, sample):
        """Mean signal of each isotope of one source sample, from the batch or the main window."""
        source = (self.batch_mean_signal if self.batch_particle_data is not None
                  else getattr(self.parent_window, 'sample_mean_signal', None))
        return dict((source or {}).get(sample) or {})

    def get_output_data(self):
        if self.input_data and self.input_data.get('type') != 'batch_sample_list':
            return self.input_data
        sample_config = self.sample_config
        if sample_config:
            # Defensively re-narrow to the node's current sample universe —
            # same source configure() passes into the dialog. Guards against
            # stale keys in sample_config (e.g. from a project saved before
            # the dialog-side pruning fix existed) resurfacing as phantom
            # 0-particle rows below; built as a local view rather than
            # mutating self.sample_config since this can run off the GUI
            # thread via _run_calculation_async.
            universe = set(self.batch_samples if self.batch_samples else
                          getattr(self.parent_window, 'sample_to_folder_map', {}).keys())
            if universe:
                sample_config = {s: c for s, c in sample_config.items()
                                 if s in universe}
        included = ([s for s, c in sample_config.items() if c.get('included')]
                    if sample_config else self.selected_samples)
        if not included:
            return None

        indiv, groups, names = [], {}, []
        if sample_config:
            for s in included:
                c = sample_config.get(s, {'sum_group': '', 'custom_name': s})
                g = c.get('sum_group', '')
                if not g:
                    indiv.append(s)
                    names.append(s)
                else:
                    groups.setdefault(g, []).append(s)
            for g in groups:
                names.append(g)
        else:
            names = list(included)
            indiv = list(included)

        def collect():
            """Filter the samples and label each particle with its output name."""
            held = self._raw_particles(order)
            return join_particles(
                [self._labelled(held[s], s, s) for s in indiv]
                + [self._labelled(held[s], g, s, sum_group=g, is_summed=True)
                   for g, ss in groups.items() for s in ss])

        order = indiv + [s for ss in groups.values() for s in ss]
        total = self._count_particles(order)
        if self.selected_isotopes:
            combined = self._share_particles(
                (tuple(i['label'] for i in self.isotopes_left()), tuple(indiv),
                 tuple((g, tuple(ss)) for g, ss in groups.items())),
                self._particle_sources(order), collect)
        else:
            combined = collect()

        csd, adt = {}, {}
        src = self.batch_sample_data or getattr(self.parent_window, 'data_by_sample', {})
        for s in included:
            sd = src.get(s)
            if sd:
                csd[s] = sd
                for dt, dv in sd.items():
                    if isinstance(dv, dict):
                        adt.setdefault(dt, {})
                        for el, val in dv.items():
                            adt[dt].setdefault(el, []).append(val)

        name_members = {}
        if sample_config:
            for s in included:
                c = sample_config.get(s, {'sum_group': '', 'custom_name': s})
                g = c.get('sum_group', '')
                name_members.setdefault(g or s, []).append(s)
        else:
            for s in included:
                name_members.setdefault(s, []).append(s)
        concentration_meta = {
            nm: combined_meta([self._concentration_meta(m) for m in mem])
            for nm, mem in name_members.items()
        }
        mean_signal = {s: self._member_means(s) for s in included}

        return {
            'type': 'multiple_sample_data', 'sample_names': names,
            'original_sample_names': list(included),
            'sample_config': self.sample_config or None,
            'data_types': adt, 'data': csd, 'particle_data': combined,
            'selected_isotopes': self.isotopes_left(),
            'total_particles': total, 'filtered_particles': len(combined),
            'sum_replicates': self.sum_replicates,
            'concentration_meta': concentration_meta,
            'mean_signal': mean_signal,
            'parent_window': self.parent_window,
        }

    def _count_particles(self, samples):
        """Particles of the chosen samples before the isotope filter."""
        sources = self._particle_sources(samples)
        if self.batch_particle_data is None:
            return sum(map(len, sources))
        held = Counter(particle_values(sources[0], 'source_sample'))
        return sum(held[s] for s in samples)

    def _labelled(self, particles, name, measured, **extra):
        """One sample's filtered particles under the name they are plotted as.

        Args:
            particles (ParticleTable): The sample's particles.
            name (str): The sample's or its group's name.
            measured (str): Sample they came from, for those that do not say.
            **extra: More values, the same for every particle.

        Returns:
            ParticleTable: New particles; the source does not change.
        """
        kept = self._filter(particles)
        return with_values(kept, {
            'source_sample': [name] * len(kept),
            'original_sample': particle_values(kept, 'original_sample', measured),
            **{key: [value] * len(kept) for key, value in extra.items()}})

    def _raw_particles(self, samples):
        """Unfiltered particles of each sample, reading a batch only once.

        Args:
            samples (list[str]): Sample names.

        Returns:
            dict: Sample name to its particles, not to be changed.
        """
        if self.batch_particle_data is None:
            return dict(zip(samples, self._particle_sources(samples)))
        held = split_by_sample(self.batch_particle_data)
        return {s: held.get(s, NO_PARTICLES) for s in samples}

    def configure(self, parent_window):
        samples = (self.batch_samples if self.batch_samples
                   else list(getattr(parent_window, 'sample_to_folder_map', {}).keys()))
        dlg = MultipleSampleSelectorDialog(
            parent_window, samples, self.selected_samples,
            self.isotopes_left(), self.sample_config,
            counts=sample_particle_counts(parent_window, samples, self.batch_particle_data),
            dilutions=sample_dilutions_for(self, samples))
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            if not warn_before_changes(parent_window, self):
                return False
            sel, iso, cfg = dlg.get_selection()
            if sel:
                self.own_dilutions = dlg.dilution.own()
                self.selected_samples = sel
                self.selected_isotopes = iso
                self.sample_config = cfg
                self.configuration_changed.emit()
                return True
        return False


class TempPassThroughNode(WorkflowNode):
    """Neutral single-input, single-output relay.

    Created by "Create Temp Node" (Manage Connections) to hold a fan-out's
    sinks in place while the user swaps in a new upstream node — passes its
    input straight through unchanged. Deliberately kept single-input, with
    no configuration or merge logic of its own: any real multi-source
    combining need already has a home in a `supports_multi_input` node
    (e.g. the Particle Filter), so this stays a plain relay rather than
    becoming a second filter with its own opinions.

    Holds NO data of its own — it is pure wiring, not a data bank. Anything
    pulling its output reads the current upstream live (``get_output_data``),
    and any value pushed into it is forwarded straight on to whatever it
    feeds (``process_data`` → ``_forward``). This is what makes a source
    swap behave correctly: reconnect a different upstream and the plots
    behind the temp update to the new source instead of showing a cached
    copy of the old one, and no second copy of the particle data is kept
    alive by the temp.
    """

    def __init__(self, parent_window=None):
        super().__init__("Temp Node", "temp_pass_through")
        self.parent_window = parent_window
        self._has_input = True
        self._has_output = True
        self.input_channels = ["input"]
        self.output_channels = ["output"]
        # Set by the scene in add_node so the relay can find its own links.
        self.scene_ref = None

    def _forward(self, data):
        """Push a value straight on to every node this temp feeds."""
        scene = getattr(self, 'scene_ref', None)
        if scene is None:
            return
        for lk in list(getattr(scene, 'workflow_links', [])):
            if lk.source_node is self and hasattr(lk.sink_node, 'process_data'):
                lk.sink_node.process_data(data)

    def process_data(self, input_data):
        # Don't store — forward. A push from the upstream (e.g. after it is
        # reconfigured) flows through to the plots behind this temp.
        self._forward(input_data)

    def get_output_data(self):
        # Pull the current upstream live rather than returning a cache, so
        # the output always reflects whatever is connected right now.
        scene = getattr(self, 'scene_ref', None)
        if scene is not None:
            for lk in getattr(scene, 'workflow_links', []):
                if lk.sink_node is self:
                    return lk.get_data()
        return None
