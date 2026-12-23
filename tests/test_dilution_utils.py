"""Tests for utils/dilution.py.

Dilution factors scale every per-volume concentration the app reports, so the
coercion (`normalize_factor`) and the filename auto-detection
(`detect_dilution_from_name`) need to behave predictably. These functions are
pure logic (no Qt); the dialog UI lives separately in tools/dilution_utils.py.
"""
import pytest

from utils import dilution as du


class TestNormalizeFactor:
    def test_passes_through_valid_float(self):
        assert du.normalize_factor(5) == 5.0
        assert du.normalize_factor(2.5) == 2.5

    def test_parses_numeric_strings(self):
        assert du.normalize_factor("3") == 3.0

    def test_clamps_below_minimum(self):
        assert du.normalize_factor(0.2) == 1.0          # default minimum 1.0
        assert du.normalize_factor(2, minimum=5) == 5.0

    def test_above_custom_minimum_passes(self):
        assert du.normalize_factor(10, minimum=5) == 10.0

    @pytest.mark.parametrize("bad", ["abc", None, object()])
    def test_invalid_falls_back_to_minimum(self, bad):
        assert du.normalize_factor(bad) == 1.0
        assert du.normalize_factor(bad, minimum=2.0) == 2.0


class TestDetectDilutionFromName:
    @pytest.mark.parametrize("name,expected", [
        ("sample_50x", 50.0),
        ("run-2.5x", 2.5),
        ("5x.csv", 5.0),
        ("AgNP_100x.h5", 100.0),
        ("sample_10x_20x", 20.0),     # last token wins
    ])
    def test_detects_valid_tokens(self, name, expected):
        assert du.detect_dilution_from_name(name) == expected

    @pytest.mark.parametrize("name", [
        "",
        None,
        "sample.csv",       # no token
        "Ag50",             # number but no 'x'
        "100xy",            # 'x' not at a token boundary
        "0.5x",             # below 1.0 -> rejected
    ])
    def test_returns_none_when_no_valid_token(self, name):
        assert du.detect_dilution_from_name(name) is None

    def test_strips_known_extensions_before_matching(self):
        assert du.detect_dilution_from_name("dust_25x.xlsx") == 25.0


class TestCombinedMeta:
    def test_replicates_of_different_dilution(self):
        """300, 390 and 480 particles in 0.02 mL each, at 100x, 100x and 50x."""
        meta = du.combined_meta([
            {"volume_ml": 0.02, "dilution_factor": d, "te_available": True} for d in (100, 100, 50)])
        per_ml = 1170 * meta["dilution_factor"] / meta["volume_ml"]
        assert per_ml == pytest.approx(1170 / (0.02 / 100 + 0.02 / 100 + 0.02 / 50))
        assert per_ml == pytest.approx(1.4625e6)

    def test_replicates_that_agree_give_their_concentration(self):
        """The same sample measured at 10x and 1000x gives the same answer together."""
        true, meta = 5e6, []
        counts = [true / d * v for d, v in ((10, 0.01), (1000, 0.05))]
        for d, v in ((10, 0.01), (1000, 0.05)):
            meta.append({"volume_ml": v, "dilution_factor": d, "te_available": True})
        both = du.combined_meta(meta)
        assert sum(counts) * both["dilution_factor"] / both["volume_ml"] == pytest.approx(true)

    def test_same_dilution_and_missing_values(self):
        one = {"volume_ml": 0.3, "dilution_factor": 7.1, "te_available": True}
        assert du.combined_meta([one, None, one]) == {
            "volume_ml": 0.6, "dilution_factor": 7.1, "te_available": True}
        assert du.combined_meta([]) == {
            "volume_ml": 0.0, "dilution_factor": 1.0, "te_available": False}
        no_volume = {"volume_ml": 0.0, "dilution_factor": 5.0, "te_available": False}
        assert du.combined_meta([no_volume, one])["te_available"] is False
        assert du.combined_meta([no_volume, dict(no_volume, dilution_factor=2.0)])["volume_ml"] == 0.0
