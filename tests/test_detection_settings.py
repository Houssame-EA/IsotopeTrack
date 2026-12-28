"""The detection settings of an isotope, and the text that tells whether they changed."""
from __future__ import annotations

import hashlib
import types

import pytest

from app.detection import add_settings
from core.detection.settings import (
    AUTO_WATERSHED,
    alpha_is_automatic,
    change,
    default_settings,
    is_hash_of,
    settings_hash,
)
from core.model import Isotope

REGIONS = [{"bounds": (3.0, 4.0), "scope": "element", "element_key": "56Fe"},
           {"bounds": (1.0, 2.0), "scope": "sample", "element_key": None}]


def test_the_text_that_is_hashed_is_the_one_of_older_versions():
    """With the old name of the isotope, and the regions in the order of their text."""
    settings = default_settings()
    text = (f"{sorted(settings.items())}"
            "[('element', 'Fe-55.9349', (3.0, 4.0)), ('sample', None, (1.0, 2.0))]")
    assert settings_hash(settings, REGIONS) == hashlib.md5(text.encode()).hexdigest()
    assert settings_hash(settings, REGIONS[::-1]) == settings_hash(settings, REGIONS)
    assert settings_hash(settings, REGIONS[1:]) != settings_hash(settings, REGIONS)


def test_changing_a_setting_back_gives_the_same_hash():
    """Also when the number comes back in another type, as from a box with decimals."""
    settings = default_settings()
    before = settings_hash(settings, [])
    assert change(settings, {"min_continuous": 3.0, "sigma": 0.6})
    assert settings_hash(settings, []) != before
    assert change(settings, {"min_continuous": 1.0, "sigma": 0.55})
    assert settings_hash(settings, []) == before


def test_what_is_the_same_already_is_not_written():
    settings = default_settings()
    assert not change(settings, {"min_continuous": 1.0, "include": True, "alpha_user_set": False,
                                 "_sigma_from_sia": False})
    assert settings == default_settings() and repr(settings) == repr(default_settings())


def test_a_whole_number_can_become_one_with_decimals():
    settings = {"manual_threshold": 10}
    change(settings, {"manual_threshold": 12.5})
    assert settings == {"manual_threshold": 12.5}
    change(settings, {"include": False, "method": "Manual"})
    assert settings == {"manual_threshold": 12.5, "include": False, "method": "Manual"}


def test_the_alpha_is_automatic_until_the_user_types_one():
    assert alpha_is_automatic(default_settings())
    assert not alpha_is_automatic({**default_settings(), "alpha_user_set": True})
    assert not alpha_is_automatic({**default_settings(), "method": "Manual"})


@pytest.mark.parametrize("written", [
    {"alpha_user_set": False}, {"min_continuous": 1.0}, {"alpha": 1e-7},
    {"_sigma_from_sia": True}, {"_sigma_from_sia": False},
    {"alpha_user_set": False, "min_continuous": 1.0, "alpha": 1e-7}])
def test_the_same_settings_written_in_another_way(written):
    """What versions up to 1.15 wrote when a sample was only opened."""
    settings, regions = default_settings(), REGIONS[:1]
    alphas = (1e-6, 1e-7)
    assert is_hash_of(settings_hash({**settings, **written}, regions), settings, regions, alphas)
    assert is_hash_of(settings_hash(settings, regions), {**settings, **written}, regions, alphas)


@pytest.mark.parametrize("changed", [
    {"min_continuous": 2}, {"alpha_user_set": True, "alpha": 1e-7}, {"sigma": 0.6},
    {"include": False}, {"method": "Manual"}])
def test_other_settings_are_not_taken_for_the_same(changed):
    settings = default_settings()
    known = settings_hash({**settings, **changed}, [])
    assert not is_hash_of(known, settings, [], (1e-6, 1e-7))
    assert not is_hash_of(settings_hash(settings, REGIONS), settings, [], (1e-6, 1e-7))


def test_new_samples_are_split_with_the_auto_watershed():
    assert default_settings()["split_method"] == AUTO_WATERSHED


@pytest.mark.parametrize(("others", "wanted"), (
    ({}, AUTO_WATERSHED),
    ({"56Fe": "1D Watershed", "48Ti": "1D Watershed"}, "1D Watershed"),
    ({"56Fe": "1D Watershed", "48Ti": "No Splitting"}, AUTO_WATERSHED)))
def test_a_new_isotope_is_split_like_the_others_of_its_sample(others, wanted):
    settings = {name: {**default_settings(), "split_method": method} for name, method in others.items()}
    window = types.SimpleNamespace(
        isotopes=[Isotope.named("107Ag")], _global_sigma=0.55, sample_parameters={"A": settings})
    add_settings(window, "A")
    assert settings["107Ag"]["split_method"] == wanted
