"""The samples that the nodes of the canvas can choose from, and their dilutions."""

import logging
import re
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from PySide6.QtWidgets import QApplication

from results.particle_reader import particle_values
from utils.dilution import detect_dilution_for_sample, normalize_factor
from widget.dilution_fields import SampleDilution

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.samples")


def window_label(w):
    """Label of a window inside batch sample names, e.g. ``W2 (B7-8)``."""
    num = getattr(w, 'window_number', '?')
    fp = getattr(w, '_project_filepath', None)
    proj_name = Path(fp).stem if fp else "Unnamed"
    return f"W{num} ({proj_name})"


def project_key(label):
    """Project name inside a window label (``W2 (B7-8)`` → ``b7-8``), or None.

    Two windows of the same project hold the same samples, so a batch may
    include only one of them. Unsaved windows (``Unnamed``) never match.
    """
    m = re.search(r"\(([^()]*)\)\s*$", str(label or ""))
    name = (m.group(1) if m else "").strip()
    if not name or name.lower() == "unnamed":
        return None
    return name.lower()


def available_samples(parent_window, wf):
    """Samples a sample node can choose from: its batch input's, else the main window's.

    Args:
        parent_window: The main window.
        wf: The sample node.

    Returns:
        set | None: Sample names, or None when they cannot be told.
    """
    if getattr(wf, 'batch_samples', None):
        return set(wf.batch_samples)
    if getattr(wf, 'batch_particle_data', None) is not None:
        return None
    mapping = getattr(parent_window, 'sample_to_folder_map', None)
    if mapping is None:
        return None
    return set(mapping.keys())


def main_windows():
    """
    Return every visible MainWindow in this process.

    Uses ``QApplication.topLevelWidgets`` so that windows opened via the
    Windows taskbar (which bypass the ``app.main_windows`` list) are also
    included.  Identifies MainWindow instances by the presence of
    ``window_number`` to avoid a circular import with ``ui/main_window.py``.

    Args:
        None

    Returns:
        list: Visible top-level widgets that are MainWindow instances,
            sorted by ``window_number``.
    """
    windows = [
        w for w in QApplication.topLevelWidgets()
        if hasattr(w, 'window_number') and w.isVisible()
    ]
    windows.sort(key=lambda w: getattr(w, 'window_number', 0))
    return windows


def concentration_meta_of(window, sample_name):
    """
    Build the per sample concentration metadata for a source window.

    Args:
        window (Any): The owning main window exposing the concentration helpers.
        sample_name (str): Sample identifier within that window.

    Returns:
        dict: Mapping with volume_ml, dilution_factor and te_available keys.
    """
    if window is None or not hasattr(window, 'effective_volume_ml'):
        return {'volume_ml': 0.0, 'dilution_factor': 1.0, 'te_available': False}
    try:
        return {
            'volume_ml': window.effective_volume_ml(sample_name),
            'dilution_factor': window.get_sample_dilution(sample_name),
            'te_available': window.has_transport_rate(),
        }
    except Exception:
        _itk_log.exception("Handled exception in concentration_meta_of")
        return {'volume_ml': 0.0, 'dilution_factor': 1.0, 'te_available': False}


def sample_dilutions_for(node, samples):
    """The dilution a sample node uses for each sample it lists.

    Args:
        node: A Single or Multi-Sample node.
        samples (list[str]): Samples the node can choose from.

    Returns:
        dict[str, SampleDilution]: Listed sample to its dilution.
    """
    if node.batch_particle_data is None:
        owners = {s: (node.parent_window, s) for s in samples}
    else:
        owners = {f"{s} [{window_label(w)}]": (w, s)
                  for w in main_windows() for s in getattr(w, 'data_by_sample', None) or {}}
    out = {}
    for listed in samples:
        window, name = owners.get(listed, (None, listed))
        stored = getattr(window, 'sample_dilutions', None)
        if isinstance(stored, Mapping):
            shared = normalize_factor(stored[name]) if name in stored else None
            detected = detect_dilution_for_sample(window, name)
        elif node.batch_particle_data is not None:
            shared = ((node.batch_concentration_meta or {}).get(listed) or {}).get('dilution_factor')
            detected = None
        else:
            continue
        own = node.own_dilutions.get(listed)
        value = own[0] if own is not None and own[1] == (shared or 1.0) else shared
        out[listed] = SampleDilution(value, shared, detected,
                                     lambda s=listed: node._concentration_meta(s))
    return out


def sample_particle_counts(parent_window, samples, batch_particle_data=None):
    """Particles per sample, for showing next to each name in the selectors.

    Args:
        parent_window: Main window holding ``sample_particle_data``.
        samples (list): Sample names.
        batch_particle_data (list | ParticleTable): Particles from a batch node, each with
            ``source_sample``; used instead of the main window when given.

    Returns:
        dict: ``{sample: count}``, or an empty dict when no particle data is
        available yet.
    """
    if batch_particle_data is not None:
        counts = Counter(particle_values(batch_particle_data, 'source_sample'))
        return {s: counts[s] for s in samples}
    spd = getattr(parent_window, 'sample_particle_data', None)
    if not isinstance(spd, Mapping) or not spd:
        return {}
    return {s: len(spd.get(s) or []) for s in samples}


def suggest_group_name(names):
    """A group name for several samples: their shared replicate root or common prefix.

    Args:
        names (list): Sample names.

    Returns:
        str: e.g. ``Influent_Day1`` for ``Influent_Day1_1`` .. ``_3``; ``Group``
        when the names share nothing.
    """
    names = [str(n) for n in names if n]
    if not names:
        return ''
    try:
        from results.insights.replicates import replicate_root
        roots = {replicate_root(n) for n in names}
        if len(roots) == 1:
            root = roots.pop()
            if root:
                return root
    except Exception:
        _itk_log.exception("Handled exception in suggest_group_name")
    import os
    prefix = os.path.commonprefix(names).rstrip(' _-.')
    return prefix or 'Group'


def count_text(n):
    """Short particle count for a sample row."""
    return f"{n:,} particles" if n != 1 else "1 particle"
