"""Read a project file part by part.

Nothing here touches a window, so :func:`read_project` can run in a worker
thread; :func:`save_export.fast_project_io.load_project_v2` gives the parts to
the main window.
"""
from __future__ import annotations

import gzip
import io
import json
import logging
import os
import pickle
import zipfile
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from core.io.particles import from_project, table_from, unpickled
from core.model import Signals
from save_export.isotope_reserve import safe_sample_name
from utils.garbage import give_back_memory, no_garbage_collection

_itk_log = logging.getLogger("IsotopeTrack.save_export.project_reader")

MEASURED = "measured_"
"""Start of the name of an array that holds the measured signal of an isotope,
in a sample where it has an isobaric correction."""

MAX_LOAD_WORKERS = 8
"""Samples decompressed at the same time while a project loads."""


def _read_sample_arrays(stored):
    """Decompress one sample's entry written by :func:`_write_sample_arrays`.

    Args:
        stored (bytes): The entry as it is in the project file.

    Returns:
        tuple: ``(time array or None, signals by mass, signals by isotope)``;
        the last ones are as they were before an isobaric correction.
    """
    with np.load(io.BytesIO(stored), allow_pickle=False) as npz:
        time_arr = npz['__time__'] if '__time__' in npz else None
        data, measured = Signals(), Signals()
        if '__mass_keys__' in npz and '__mass_safe_keys__' in npz:
            for mass, key in zip(npz['__mass_keys__'], npz['__mass_safe_keys__']):
                data[float(mass)] = npz[str(key)]
        for key in npz.files:
            if key.startswith(MEASURED):
                measured[key.removeprefix(MEASURED)] = npz[key]
    return time_arr, data, measured


def _read_all_arrays(zf, entries):
    """Read the raw signals of many samples, several at a time.

    Decompressing takes most of the time and can use all processor cores. Only
    a few samples are read ahead, so the compressed data does not pile up in
    memory.

    Args:
        zf (zipfile.ZipFile): Project archive opened for reading.
        entries (list[tuple[str, str]]): ``(sample, entry path)`` pairs.

    Yields:
        tuple: ``(sample, *arrays)``, with the output of
        :func:`_read_sample_arrays`, in order.
    """
    workers = max(1, min(len(entries), os.cpu_count() or 4, MAX_LOAD_WORKERS))
    pool = ThreadPoolExecutor(max_workers=workers)
    waiting = deque()
    try:
        for name, path in entries:
            waiting.append((name, pool.submit(_read_sample_arrays, zf.read(path))))
            if len(waiting) > workers:
                done, job = waiting.popleft()
                yield done, *job.result()
        while waiting:
            done, job = waiting.popleft()
            yield done, *job.result()
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


def _unpack_metadata(stored, compression):
    """The settings and results of a project as they were saved.

    The particles of a Batch Windows node, which can be from many windows, are
    turned into a table here, before the signals are read: as dictionaries they
    need several GB.

    Args:
        stored (bytes): The ``metadata.dat`` entry.
        compression (str): ``"lz4"`` or ``"gzip"``.

    Returns:
        dict: What :func:`_restore_metadata` gives to the main window.
    """
    if compression == 'lz4':
        try:
            import lz4.frame as lz4f
        except ImportError:
            raise RuntimeError(
                "This project was saved with lz4 compression, but the lz4 "
                "package is not available in this installation, so it cannot "
                "be opened. Install it with 'pip install lz4' (or reinstall "
                "IsotopeTrack) and try again."
            ) from None
        unpacked = lz4f.decompress(stored)
    else:
        unpacked = gzip.decompress(stored)
    metadata = unpickled(unpacked)
    for node in (metadata.get("canvas_workflow") or {}).get("workflow_nodes") or ():
        batch = node.get("batch_output_snapshot")
        if batch:
            batch["particle_data"] = table_from(batch.get("particle_data"))
    return metadata


def _read_spectrum(zf, sample_name, n_snapshots, meta, stored):
    """Read the resolved spectrum of one sample.

    Args:
        zf (zipfile.ZipFile): Project archive opened for reading.
        sample_name (str): Sample name.
        n_snapshots (int): Number of snapshots in the spectrum.
        meta (dict | None): Its entry in the manifest's ``spectrum_meta``.
        stored (set[str]): Entry names of the archive.

    Returns:
        dict: What the main window keeps in ``sample_raw_spectrum``.
    """
    safe_name = safe_sample_name(sample_name)
    spectrum = np.load(io.BytesIO(zf.read(f'spectra/{safe_name}.npy')), allow_pickle=False)
    entry = {'spectrum': spectrum, 'n_snapshots': int(n_snapshots)}
    masses_name = f'spectra/{safe_name}.masses.npy'
    if meta and masses_name in stored:
        entry['masses'] = np.load(io.BytesIO(zf.read(masses_name)), allow_pickle=False)
        entry['windows'] = [tuple(w) for w in meta.get('windows') or []]
        entry['single_ion_area'] = meta.get('single_ion_area')
        entry['source'] = meta.get('source')
    return entry


def read_project(filepath, report):
    """Read a project file part by part, without touching any window.

    Args:
        filepath (Path): Project file.
        report (callable): Called with ``(percent, message)``.

    Yields:
        tuple: ``("manifest", manifest)``, ``("metadata", metadata)``, then for
        the samples ``("arrays", name, (time array, signals, measured))``,
        ``("particles", name, table)`` and ``("spectrum", name, entry)``.
    """
    with zipfile.ZipFile(filepath, 'r') as zf:
        manifest = json.loads(zf.read('manifest.json'))
        yield "manifest", manifest

        report((5, "Loading metadata..."))
        metadata = _unpack_metadata(zf.read('metadata.dat'), manifest.get('compression', 'lz4'))
        report((10, "Restoring settings..."))
        yield "metadata", metadata
        del metadata

        names = manifest.get('sample_names', [])
        total = max(len(names), 1)
        stored = set(zf.namelist())
        entries = [(name, f'arrays/{safe_sample_name(name)}.npz') for name in names]
        entries = [(name, path) for name, path in entries if path in stored]
        for idx, (name, *arrays) in enumerate(_read_all_arrays(zf, entries)):
            report((15 + int(40 * idx / total), f"Loading arrays: {name}"))
            yield "arrays", name, tuple(arrays)

        for idx, name in enumerate(names):
            report((55 + int(40 * idx / total), f"Loading particles: {name}"))
            path = f'particles/{safe_sample_name(name)}.pkl'
            particles = []
            if path in stored:
                with no_garbage_collection():
                    particles = from_project(pickle.loads(zf.read(path)))
            yield "particles", name, particles

        details = manifest.get('spectrum_meta') or {}
        for name, n_snapshots in (manifest.get('raw_spectra') or {}).items():
            if f'spectra/{safe_sample_name(name)}.npy' not in stored:
                continue
            try:
                entry = _read_spectrum(zf, name, n_snapshots, details.get(name), stored)
            except (ValueError, OSError):
                _itk_log.exception(f"Could not read the resolved spectrum of {name}")
                continue
            yield "spectrum", name, entry
    give_back_memory()
