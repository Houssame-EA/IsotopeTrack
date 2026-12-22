"""The Particle Classifier window: clicking through it, and what the node reads back."""

import sys

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QPushButton

from tools import particle_classifier_simple_dialog as psd
from tools.particle_classifier_node import ParticleClassifierNode
from utils import native_menu


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(sys.argv)


def _sample(name, isotopes):
    return {
        'type': 'sample_data',
        'sample_name': name,
        'data': {},
        'particle_data': [{'elements': {iso: 1.0 for iso in isotopes}}],
        'selected_isotopes': [{'label': iso} for iso in isotopes],
        'total_particles': 1,
        'concentration_meta': {name: {}},
        'parent_window': None,
    }


class _SystemMenu:
    """Stands in for the macOS menu and picks the isotope with a given name."""

    def __init__(self):
        self.pick = None

    def popup(self, entries, pos):
        return next((e.action for e in entries if e.text == self.pick), None)


@pytest.fixture
def system_menu(qapp):
    """Show every menu through the stand-in, as on a Mac."""
    menu = _SystemMenu()
    native_menu.uninstall_native_menus()
    assert native_menu.install_native_menus(qapp, backend=menu)
    yield menu
    native_menu.uninstall_native_menus()


@pytest.fixture
def window(qapp):
    """An open classifier window with two samples."""
    d = psd.SimpleClassifierDialog(
        None, [_sample("SampleA", ["60Ni", "107Ag", "56Fe"]), _sample("SampleB", ["197Au"])])
    d.show()
    qapp.processEvents()
    yield d
    d.close()
    d.deleteLater()


def _click_plus(window, row):
    """Click the + of a row: 0 must have, 1 at least one, 2 exactly one, 3 must not."""
    QTest.qWait(20)
    buttons = [b for b in window.findChildren(QPushButton, "addIso") if b.isVisible()]
    assert len(buttons) == 4
    QTest.mouseClick(buttons[row], Qt.LeftButton)
    QTest.qWait(20)


class TestClicking:
    def test_plus_adds_isotopes_from_the_system_menu(self, window, system_menu):
        """Isotopes picked one after another land in the row that was clicked."""
        QTest.mouseClick(window._btn_new, Qt.LeftButton)
        for row, isotope in ((0, "60Ni"), (0, "107Ag"), (3, "56Fe"), (1, "197Au")):
            system_menu.pick = isotope
            _click_plus(window, row)
        rule = window._current_rule()
        assert rule["must"] == ["60Ni", "107Ag"]
        assert rule["must_not"] == ["56Fe"] and rule["any"] == ["197Au"]
        chips = [b.text() for b in window.findChildren(QPushButton, "chipHave") if b.isVisible()]
        assert chips == ["+ 60Ni", "+ 107Ag"]

    def test_closing_the_menu_adds_nothing(self, window, system_menu):
        """Opening the menu without choosing leaves the rule as it was."""
        QTest.mouseClick(window._btn_new, Qt.LeftButton)
        _click_plus(window, 0)
        assert window._current_rule()["must"] == []

    def test_chip_removes_its_isotope(self, window):
        """Clicking an isotope takes it out of the rule."""
        window._add_group()
        window._add_isotope("must", "60Ni")
        QTest.qWait(20)
        chip = next(b for b in window.findChildren(QPushButton, "chipHave") if b.isVisible())
        QTest.mouseClick(chip, Qt.LeftButton)
        assert window._current_rule()["must"] == []

    def test_clicking_a_combination(self, window):
        """A combination adds all its isotopes, and shows the group it is then in."""
        area = window._combo_list.viewport()
        where = window._combo_list.visualRect(window._combo_list.model().index(0, 0)).center()
        QTest.mouseClick(area, Qt.LeftButton, Qt.NoModifier, where)
        assert set(window._current_rule()["must"]) == {"60Ni", "107Ag", "56Fe"}
        window._recompute_counts()
        assert window._combo_list.item(0).toolTip() == "In: Group 1"

    def test_group_list_shows_names_counts_and_colours(self, window):
        """Rows follow the groups, and keep their coloured square."""
        window._add_group()
        window._add_isotope("must", "60Ni")
        window._add_group()
        window._recompute_counts()
        rows = [window._group_list.item(i) for i in range(window._group_list.count())]
        assert [r.text().split("·")[1].strip() for r in rows] == ["1", "0"]
        assert not any(r.icon().isNull() for r in rows)

    def test_particles_are_searched_for_isotopes_once(self, window, monkeypatch):
        """Editing a rule does not go through all particles again."""
        window._add_group()
        monkeypatch.setattr(psd, "source_labels", lambda source: pytest.fail("searched again"))
        window._add_isotope("must", "60Ni")
        window._remove_isotope("must", "60Ni")


def test_there_is_one_editor(window):
    """The older editor is gone from the window."""
    assert not any("lassic" in b.text() for b in window.findChildren(QPushButton))


class TestNodeConfigureRoundTrip:
    def test_configure_reads_back_dialog_state_on_accept(self, qapp, monkeypatch):
        node = ParticleClassifierNode()
        node.input_data = _sample("SampleA", ["60Ni"])

        class _FakeDialog:
            def __init__(self, *a, **kw): pass
            def exec(self): return QDialog.Accepted
            def get_definitions(self):
                return [{'id': 'x', 'target_sample': 'SampleA',
                         'expression_text': '60Ni', 'match_mode': 'partial',
                         'group_name': None, 'color': None}]
            def get_groups(self): return {'G': '#3B82F6'}
            def get_overlap_mode(self): return 'priority'
            def get_unmatched_mode(self): return 'discard'
            def get_unclassified_color(self): return '#9CA3AF'
            def get_selected_sources(self): return ['SampleA']
            def get_has_unresolved_issues(self): return True
            def get_group_pooling_policies(self): return {'G': 'drop_mfc'}
            def get_confound_dismissals(self):
                return [{'id_a': 'x', 'id_b': 'y', 'expr_a': '60Ni',
                         'expr_b': '60Ni+107Ag'}]

        monkeypatch.setattr(psd, "SimpleClassifierDialog", _FakeDialog)
        result = node.configure(None)
        assert result is True
        assert node.definitions[0]['expression_text'] == '60Ni'
        assert node.groups == {'G': '#3B82F6'}
        assert node.overlap_mode == 'priority'
        assert node.unmatched_mode == 'discard'
        assert node.selected_sources == ['SampleA']
        assert node._has_unresolved_issues is True
        assert node.group_pooling_policies == {'G': 'drop_mfc'}
        assert node.confound_dismissals == [
            {'id_a': 'x', 'id_b': 'y', 'expr_a': '60Ni',
             'expr_b': '60Ni+107Ag'}]

    def test_configure_returns_false_on_cancel(self, qapp, monkeypatch):
        node = ParticleClassifierNode()
        node.input_data = _sample("SampleA", ["60Ni"])

        class _FakeDialog:
            def __init__(self, *a, **kw): pass
            def exec(self): return QDialog.Rejected

        monkeypatch.setattr(psd, "SimpleClassifierDialog", _FakeDialog)
        assert node.configure(None) is False
        assert node.definitions == []  # untouched
