"""What is known about a sample besides its signals.

Every mass that was measured, the method, the instrument settings, what was
blanked and how long the run was are read once, from the run folder or file of
the sample. They stay with the :class:`~core.model.sample.Sample` and are saved
in the project, so they are still there on a computer that does not have the
run folder.

A project of an older version does not hold all of it: :func:`complete` reads
the rest if the run folder can still be reached.
"""
from __future__ import annotations

import os
from pathlib import Path

from core.model import Isotope
from core.model.sample import UNSET
from loading.nu_blanking import method_blanking
from loading.sample_reader import (
    DETAIL_READERS, read_details, source_is_readable, source_kind)
from loading.tofwerk_tuning import notch_blanking
from loading.vitesse_loading import acquisition_summary


def keep(sample, details):
    """Give a sample what was read from its run folder or file.

    Args:
        sample (Sample): The sample.
        details (dict): Output of :func:`loading.sample_reader.read_details`.
    """
    for name in DETAIL_READERS[source_kind(sample.info.source)]:
        setattr(sample.info, name, details.get(name, UNSET))
    sample.info.source_checked = True


def complete(sample, again=False):
    """Read what is not known yet about a sample, if its folder or file is there.

    Args:
        sample (Sample): The sample.
        again (bool): Look for the folder even when this was already done in
            this session. A drive that is gone can take seconds to answer, so
            this is only for something the user asked for.
    """
    info = sample.info
    if not info.source or (info.source_checked and not again):
        return
    info.source_checked = True
    unknown = [name for name in DETAIL_READERS[source_kind(info.source)]
               if not getattr(info, name)]
    if unknown and source_is_readable(info.source):
        for name, value in read_details(info.source, unknown).items():
            setattr(info, name, value)


def complete_all(samples):
    """Read what is not known yet about every sample, before a project is saved.

    Args:
        samples (SampleStore): The samples of the project.
    """
    there = {}
    for sample in list(samples.values()):
        if not sample.info.source or sample.info.source_checked:
            continue
        parent = Path(sample.info.source).parent
        if parent not in there:
            there[parent] = os.path.exists(parent)
        if there[parent]:
            complete(sample)
        else:
            sample.info.source_checked = True


def masses(sample):
    """Every mass measured in a sample, selected or not.

    Args:
        sample (Sample | None): The sample.

    Returns:
        list[float] | None: The masses, None when they are not known, as for
        data files.
    """
    if sample is None:
        return None
    if sample.info.masses:
        return sample.info.masses
    signals = sample.signals
    if not signals.reserve_masses:
        return None
    in_memory = (*(signals.channels or ()), *(signals.session_reserve or ()))
    return sorted({*(Isotope.named(name).mass for name in in_memory),
                   *map(float, signals.reserve_masses)})


def blanking(sample):
    """What the instrument blanked or weakened in a sample.

    Args:
        sample (Sample | None): The sample.

    Returns:
        dict | None: Output of :func:`loading.nu_blanking.read_nu_blanking` for
        a Nu run, or only the windows of the method when the rest is not known.
        Output of :func:`loading.tofwerk_tuning.notch_blanking` for a TOFWERK
        file.
    """
    if sample is None:
        return None
    info = sample.info
    if info.source and source_kind(info.source) == "tofwerk":
        return notch_blanking(info.tuning or None)
    return info.blanking or method_blanking(info.run_info)


def acquisition(sample):
    """Dwell time, accumulations, cycles and length of the run of a sample.

    Args:
        sample (Sample | None): The sample.

    Returns:
        dict | None: Output of
        :func:`loading.vitesse_loading.acquisition_summary`.
    """
    if sample is None:
        return None
    return sample.info.acquisition or acquisition_summary(sample.info.run_info or None)
