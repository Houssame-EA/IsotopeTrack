"""The data model: samples in a :class:`SampleStore`, particles in a :class:`ParticleTable`."""
from core.model.particles import (
    ISOTOPE_FIELDS,
    ParticleTable,
    note_particles_changed,
    particles_revision,
)
from core.model.sample import (
    LEGACY_FIELDS,
    UNSET,
    Sample,
    SampleDetection,
    SampleFlagView,
    SampleInfo,
    SampleParticles,
    SampleSignals,
    SampleStore,
    SampleView,
    install_legacy_attributes,
)

__all__ = [
    "ISOTOPE_FIELDS",
    "LEGACY_FIELDS",
    "UNSET",
    "ParticleTable",
    "Sample",
    "SampleDetection",
    "SampleFlagView",
    "SampleInfo",
    "SampleParticles",
    "SampleSignals",
    "SampleStore",
    "SampleView",
    "install_legacy_attributes",
    "note_particles_changed",
    "particles_revision",
]
