"""How the laser window shows its images, as plain values for a project file."""
from __future__ import annotations

from dataclasses import asdict, fields

from ui.laser.look import Look


def state_of(window):
    """What the user chose in a window.

    Args:
        window (LaserWindow): The window.

    Returns:
        dict: Plain values, for :func:`show_state`.
    """
    region = window.large.region
    return {
        "open": window.list.currentRow(), "chosen": list(window.chosen), "active": window.isotope,
        "unit": window.unit, "which": window.which.currentText(), "kind": window.look_row.shows,
        "below": window.look_row.other.currentData(), "single": window.single,
        "look": asdict(window.look), "looks": {name: [look.colors, look.reverse] for name, look in window.looks.items()},
        "typed": [[*what, list(ends)] for what, ends in window.typed.items()],
        "delays": [[*key, delay] for key, delay in window._delays.items()],
        "region": None if region is None else [[part.start, part.stop] for part in region],
        "page": window._page_design if window.builder is None else window.builder.spec}


def show_state(window, state):
    """Show the images of a window as they were when they were saved.

    Args:
        window (LaserWindow): The window; its images are those of the file already.
        state (dict): From :func:`state_of`. What is missing stays as the app chooses it.
    """
    known = {one.name for one in fields(Look)}
    window.look_row.show_look(Look(**{name: value for name, value in state.get("look", {}).items() if name in known}))
    window.looks = {name: Look(*colors) for name, colors in state.get("looks", {}).items()}
    window.typed = {(name, unit): tuple(ends) for name, unit, ends in state.get("typed", ())}
    window._delays = {(path, part): delay for path, part, delay in state.get("delays", ())}
    window.single = bool(state.get("single"))
    window._page_design, builder, window.builder = state.get("page"), window.builder, None
    if builder is not None:
        builder.close()
        builder.deleteLater()
    if state.get("unit") in window.units:
        window.unit = state["unit"]
        window.units[window.unit].setChecked(True)
    window.which.setCurrentText(state.get("which", ""))
    window._list_images(state.get("open", 0))
    chosen = [name for name in state.get("chosen", ()) if name in window._small]
    if chosen:
        window.chosen, window._active = chosen, state.get("active")
    window.look_row.kind.setCurrentText(state.get("kind", ""))
    window.look_row.other.setCurrentIndex(max(0, window.look_row.other.findData(state.get("below"))))
    window._draw()
    region = state.get("region")
    window.facts.region.setChecked(False)
    if region and window.image is not None:
        window.facts.region.setChecked(True)
        window.large.place_region(*region)
