"""Times in which the autoblanker had closed a mass: finding them, and the bands on a plot."""
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core.checks.closed import MOST_RANGES, closed_points, closed_together
from core.detection.exclusions import kept_points
from ui.widgets.closed_bands import ClosedBands, show_closed
from widget.custom_plot_widget import EnhancedPlotWidget

STEP = 1e-4


def found(**signals):
    """What is closed in some signals."""
    return list(closed_together(signals.items(), 0.0, STEP))[-1]


def signal(*closed, points=50_000):
    """A quiet signal without the points from the first to before the second of each pair."""
    counts = np.ones(points, dtype=np.float32)
    for first, end in closed:
        counts[first:end] = np.nan
    return counts


def region(bounds):
    return {"bounds": bounds, "scope": "element", "element_key": "34S"}


def test_nothing_is_closed():
    assert found(Fe=signal(), S=signal()) == []
    assert closed_points(signal()).shape == (0, 2)


def test_isotopes_with_the_same_times_are_together():
    one, other, _ = signal((100, 300)), signal((0, 20), (49_000, 50_000)), None
    first, second = found(S=one, Cl=one.copy(), Au=other, Fe=signal())
    assert first.names == ("Au",) and second.names == ("S", "Cl")
    assert first.share == pytest.approx(1020 / 50_000) and second.share == pytest.approx(0.004)
    assert second.spans == pytest.approx(np.array([[0.01, 0.0299]]))


@pytest.mark.parametrize("closed", [[(100, 300)], [(0, 5)], [(49_990, 50_000)], [(7, 8)], [(0, 9), (12, 40), (9000, 9001)]])
def test_the_ranges_leave_out_every_closed_point(closed):
    counts, time = signal(*closed), np.arange(50_000) * STEP
    (one,) = found(S=counts)
    regions = [region(bounds) for bounds in one.ranges()]
    kept = kept_points(time, regions)
    assert np.isfinite(counts[kept]).all() and kept.sum() >= 50_000 - np.isnan(counts).sum() - 30 * len(closed)
    assert one.is_left_out(regions) and not one.is_left_out(regions[1:]) and not one.is_left_out([])


def test_many_closed_times_become_a_few_ranges():
    rng = np.random.default_rng(1)
    starts = np.sort(rng.choice(np.arange(5, 490), 200, replace=False)) * 100
    counts = signal(*((start, start + 20) for start in starts))
    (one,) = found(S=counts)
    ranges = one.ranges()
    assert len(one.spans) == 200 and len(ranges) == MOST_RANGES
    assert all(end < start for (_, end), (start, _) in zip(ranges, ranges[1:]))
    assert one.is_left_out([region(bounds) for bounds in ranges])


def test_the_bands_and_the_ranges_on_a_plot():
    app = QApplication.instance() or QApplication([])
    plot, time = EnhancedPlotWidget(), np.arange(50_000) * STEP
    plot.resize(600, 300)
    assert show_closed(plot, time, signal()) == [] and not _bands(plot)
    counts = signal((10_000, 20_000), (30_000, 30_002))
    (one,) = found(S=counts)
    plot.set_exclusion_regions([region(bounds) for bounds in one.ranges()] + [region((4.0, 4.2))])
    assert show_closed(plot, time, counts) == one.ranges()
    (bands,) = _bands(plot)
    assert bands.spans == pytest.approx(np.array([[1.0, 2.0], [3.0, 3.0002]]), abs=STEP)
    assert [item.brush.color().alpha() == 0 for item in plot.exclusion_items()] == [True, True, False]
    plot.show()
    for view in ((0, 5), (1.2, 1.4), (2.2, 2.4)):
        plot.setXRange(*view, padding=0)
        app.processEvents()
        assert not plot.grab().isNull()
    plot.close()
    plot.deleteLater()


def _bands(plot):
    return [item for item in plot.getPlotItem().items if isinstance(item, ClosedBands)]
