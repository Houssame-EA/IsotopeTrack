"""Single source of truth for IsotopeTrack's calibration methods.

There are two families:

* **Transport-rate methods.** Each has a *display label* — shown in the UI and
  stored in saved projects (e.g. ``"Liquid weight"``) — and a *signal name* —
  the string the calibration window emits to
  ``MainWindow.handle_calibration_result`` (e.g. ``"Weight Method"``). These two
  naming schemes were previously duplicated, by hand, across ~13 modules.
* **Ionic calibration.** A single method, :data:`IONIC`.

Centralising the names, their mapping, and their order here means adding a
transport-rate method is a single :func:`register_transport` call (plus wiring
the method's widget in ``calibration_methods/TE.py``), instead of editing string
literals in many files.

The module imports nothing heavy (no PySide6), so the name data is unit-testable
without a display server — see ``tests/test_calibration_registry.py``.
"""
from __future__ import annotations

from core.calibration.sensitivity import SENSITIVITY


class TransportMethod:
    """One transport-rate calibration method.

    Args:
        label: Display name, also the value stored in saved projects
            (e.g. ``"Liquid weight"``).
        signal_name: Name emitted to ``handle_calibration_result``
            (e.g. ``"Weight Method"``).
    """

    def __init__(self, label, signal_name):
        self.label = label
        self.signal_name = signal_name

    def __repr__(self):
        return f"TransportMethod({self.label!r} -> {self.signal_name!r})"


_TRANSPORT = []


def register_transport(method):
    """Register a :class:`TransportMethod` (returns it)."""
    _TRANSPORT.append(method)
    return method


# Order matches the historic default list ["Liquid weight", "Number based",
# "Mass based"] and the historic _METHOD_SIGNAL_MAP in calibration_methods/TE.py.
register_transport(TransportMethod("Liquid weight", "Weight Method"))
register_transport(TransportMethod("Number based", "Particle Method"))
register_transport(TransportMethod("Mass based", "Mass Method"))


#: The ionic calibration method name (stored/emitted verbatim).
IONIC = SENSITIVITY


def transport_methods():
    """All transport methods in registration order."""
    return list(_TRANSPORT)


def default_transport_labels():
    """Ordered display labels, e.g. ``['Liquid weight', 'Number based', 'Mass based']``."""
    return [m.label for m in _TRANSPORT]


def transport_signal_names():
    """Signal names the calibration window emits, e.g. ``['Weight Method', ...]``."""
    return [m.signal_name for m in _TRANSPORT]


def label_to_signal_map():
    """Display label -> signal name (the old ``_METHOD_SIGNAL_MAP``)."""
    return {m.label: m.signal_name for m in _TRANSPORT}


def is_ionic(name):
    """True if ``name`` is the ionic calibration method."""
    return name == IONIC


def is_transport_signal(name):
    """True if ``name`` is one of the transport-rate *signal* names."""
    return name in transport_signal_names()


FLOW_RATE_UNITS = {"µL/min": 1.0 / 60.0, "mL/min": 1000.0 / 60.0, "µL/s": 1.0}
"""Sample flow rate units the user can choose, with their factor to µL/s."""

DEFAULT_FLOW_RATE_UNIT = "µL/min"


def flow_rate_to_ul_s(value, unit):
    """Convert a sample flow rate to µL/s.

    Args:
        value (float): Flow rate in *unit*.
        unit (str): One of :data:`FLOW_RATE_UNITS`.

    Returns:
        float: Flow rate in µL/s.
    """
    return float(value) * FLOW_RATE_UNITS.get(unit, FLOW_RATE_UNITS[DEFAULT_FLOW_RATE_UNIT])


def flow_rate_from_ul_s(ul_s, unit):
    """Convert a flow rate in µL/s back to *unit*.

    Args:
        ul_s (float): Flow rate in µL/s.
        unit (str): One of :data:`FLOW_RATE_UNITS`.

    Returns:
        float: Flow rate in *unit*.
    """
    return float(ul_s) / FLOW_RATE_UNITS.get(unit, FLOW_RATE_UNITS[DEFAULT_FLOW_RATE_UNIT])


def transport_efficiency_percent(transport_rate_ul_s, flow_rate_ul_s):
    """Transport efficiency in %, the share of the sample flow that reaches the plasma.

    Efficiency = transport rate / sample flow rate.

    Args:
        transport_rate_ul_s (float | None): Transport rate in µL/s.
        flow_rate_ul_s (float | None): Sample flow rate in µL/s.

    Returns:
        float | None: Efficiency in %, or None when either value is missing.
    """
    if not transport_rate_ul_s or not flow_rate_ul_s or flow_rate_ul_s <= 0:
        return None
    return 100.0 * float(transport_rate_ul_s) / float(flow_rate_ul_s)


def flow_rate_summary(window):
    """The window's sample flow rate and the efficiency of its average transport rate.

    Args:
        window: Main window holding ``sample_flow_rate_ul_s``,
            ``sample_flow_rate_unit`` and ``average_transport_rate``.

    Returns:
        tuple[str, str] | None: ``("20.00 µL/min", "67.74 %")``, or None when
        no flow rate is set. The efficiency reads "—" without a transport rate.
    """
    flow = getattr(window, 'sample_flow_rate_ul_s', None)
    if not flow:
        return None
    unit = getattr(window, 'sample_flow_rate_unit', DEFAULT_FLOW_RATE_UNIT) or DEFAULT_FLOW_RATE_UNIT
    eff = transport_efficiency_percent(getattr(window, 'average_transport_rate', 0), flow)
    flow_text = f"{flow_rate_from_ul_s(flow, unit):.2f} {unit}"
    return flow_text, (f"{eff:.2f} %" if eff is not None else "—")
