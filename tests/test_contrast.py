"""Colours that can be seen on the background of a plot."""
import pytest
from PySide6.QtGui import QColor

from tools.theme import theme
from ui.widgets.signal_curves import HIGHEST, INTEGRATED
from utils.contrast import VISIBLE, contrast, visible_on
from widget.colors import element_colors

pytestmark = pytest.mark.usefixtures("no_errors")


@pytest.mark.parametrize("ground", ["#ffffff", "#1e1e1e"])
def test_every_colour_of_a_particle_can_be_seen(ground):
    """Beige and light yellow points were lost on the white background."""
    colors = [shade for dark, light, _ in element_colors.values() for shade in (dark, light)]
    for color in [*map(QColor, colors), INTEGRATED, HIGHEST]:
        found = visible_on(color, ground)
        assert contrast(found, ground) >= VISIBLE * 0.99 and found.alpha() == color.alpha()
        if contrast(color, ground) >= VISIBLE:
            assert found == color


def test_the_points_follow_the_theme(project_window):
    window = project_window
    window.detect_particles()
    mode = theme.palette.name
    try:
        for name, ground in (("light", "#ffffff"), ("dark", "#1e1e1e"), ("light", "#ffffff")):
            theme.set_theme(name)
            points = [item for item in window.plot_widget.getPlotItem().items
                      if getattr(item, "_role", None) in ("particle_integration", "peak_maximum")]
            assert len(points) == 2
            for item in points:
                assert contrast(item.opts["brush"].color(), ground) >= VISIBLE * 0.99
    finally:
        theme.set_theme(mode)
