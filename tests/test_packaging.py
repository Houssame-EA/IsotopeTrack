"""The build files of the packaged apps name what the app only finds by name."""
from __future__ import annotations

import re

import pytest

from results.cluster.som import SelfOrganizingMap
from tests.conftest import REPO_ROOT

SPECS = ("IsotopeTrack_M.spec", "IsotopeTrack_W.spec")


def modules_in(spec):
    """The modules of the app that a build file adds by name."""
    text = (REPO_ROOT / "packaging" / spec).read_text(encoding="utf-8")
    return set(re.findall(r"^\s*'([\w.]+)',", text[text.index("hiddenimports=["):], flags=re.MULTILINE))


@pytest.mark.parametrize("spec", SPECS)
def test_the_name_of_a_saved_map_is_in_the_packaged_app(spec):
    """Nothing imports it, but a project with a self-organizing map is saved and opened by this name."""
    assert SelfOrganizingMap.__module__ in modules_in(spec)


@pytest.mark.parametrize("spec", SPECS)
def test_the_named_modules_exist(spec):
    gone = [name for name in modules_in(spec) if name.startswith("results.")
            and not (REPO_ROOT / (name.replace(".", "/") + ".py")).is_file()
            and not (REPO_ROOT / name.replace(".", "/")).is_dir()]
    assert gone == []
