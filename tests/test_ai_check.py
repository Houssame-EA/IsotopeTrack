"""The check of the figures of the AI: right ones are found right, wrong ones wrong, and the rest is called not checked."""
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from PySide6.QtWidgets import QApplication, QBoxLayout

from results.ai.check import DIFFERENT, PART, SAME, UNKNOWN, check_result, request
from results.ai.check_groups import groups_in
from results.ai.check_values import Values, columns_in, factor_in, flat
from results.ai.check_view import HIDE, SAID, SHOW, CheckedFigure, figure_widget
from results.ai.data import Dataset
from results.ai.private_names import Names, PrivateDataset, with_real_names
from results.ai.report import build_html
from results.ai.sandbox import execute, result_digest
from results.ai.saved_chats import plain, record_check, result_of
from results.ai.synthetic import make_dataset

BINS = "fig, ax = plt.subplots()\nbins = np.logspace(-1, 2, 40)\nti = col('mass_fg', 'Ti')\nof = lambda s: df.loc[df['sample'] == s, ti].dropna()\n"
END = "\nax.set_xscale('log'); ax.set_xlabel('48Ti mass (fg)'); ax.set_ylabel('Particles')"
EACH = "\nfor s in samples:\n    "
MASS = "\nax.set_ylabel('48Ti mass (fg)')"

RIGHT = {
    "outlines": BINS + EACH + "ax.hist(of(s), bins=bins, histtype='step', label=s)" + END,
    "filled outlines": BINS + EACH + "ax.hist(of(s), bins=bins, histtype='stepfilled', label=s)" + END,
    "with the fit": BINS + EACH + "lognormal_hist(ax, of(s), bins, label=s, unit='fg')" + END,
    "density": BINS + EACH + "ax.hist(of(s), bins=bins, density=True, label=s)" + END,
    "numpy and stairs": BINS + "ax.stairs(*np.histogram(df[ti].dropna(), bins=bins))" + END,
    "sideways": BINS + "ax.hist(df[ti].dropna(), bins=50, orientation='horizontal')" + MASS,
    "logarithm": BINS + "ax.hist(np.log10(df[col('size', 'Ti')].dropna()), bins=50); ax.set_xlabel('log10 Ti diameter (nm)')",
    "attograms": BINS + "ax.hist(df[ti].dropna() * 1000, bins=50); ax.set_xlabel('Ti mass (ag)')",
    "a plot for each sample": "fig, axs = plt.subplots(1, 3, sharex=True)\nfor a, s in zip(axs, samples):\n"
                              "    a.hist(df.loc[df['sample'] == s, col('size', 'Fe')].dropna(), bins=40); a.set_title(s)\naxs[0].set_xlabel('56Fe diameter (nm)')",
    "only one isotope": BINS + "ax.hist(df.loc[df['n_elements'] == 1, ti].dropna(), bins=bins)" + END,
    "boxes": BINS + "ax.boxplot([of(s) for s in samples], tick_labels=samples)" + MASS,
    "violins": BINS + "ax.violinplot([np.log10(of(s)) for s in samples]); ax.set_xticks([1, 2, 3], samples); ax.set_ylabel('log10 48Ti mass (fg)')",
    "points": BINS + "ax.scatter(df[ti], df[col('size', 'Ti')]); ax.set_xlabel('Ti mass (fg)'); ax.set_ylabel('Ti diameter (nm)')",
    "points of a line": BINS + "ax.plot(df['t_start'], df[ti], '.'); ax.set_xlabel('Time (s)')" + MASS,
    "two colours": BINS + "hi = df[ti] > 1\nfor m in (hi, ~hi):\n    ax.scatter(df[ti][m], df[col('size', 'Ti')][m])\n"
                          "ax.set_xlabel('Ti mass (fg)'); ax.set_ylabel('Ti diameter (nm)')",
    "numbers": BINS + "ax.bar(samples, [(df['sample'] == s).sum() for s in samples]); ax.set_ylabel('Particles')",
    "medians": BINS + "ax.bar(samples, [round(of(s).median(), 3) for s in samples]); ax.set_ylabel('Median 48Ti mass (fg)')",
    "percent": BINS + "ax.barh(elements[:5], [100 * df[col('counts', e)].notna().mean() for e in elements[:5]]); ax.set_xlabel('% of particles')",
    "groups of bars": BINS + "for i, s in enumerate(samples):\n    ax.bar(np.arange(2) + i * 0.25, [df.loc[df['sample'] == s, col('counts', e)].notna().sum() "
                             "for e in ('Ti', 'Fe')], 0.25, label=s)\nax.set_xticks([0.25, 1.25], ['Ti', 'Fe'])",
    "combinations": BINS + "c = df['combo'].value_counts().head(6)\nax.barh(c.index, c.values)",
}

WRONG = {
    "small ones left out": (BINS + "ax.hist(df[ti][df[ti] > 1], bins=bins)" + END, "are not in it"),
    "another isotope": (BINS + "ax.hist(df[ti].dropna(), bins=bins); ax.set_xscale('log'); ax.set_xlabel('56Fe mass (fg)')", "says 56Fe, but it shows 48Ti"),
    "another unit": (BINS + "ax.hist(df[ti].dropna(), bins=60); ax.set_xlabel('Ti diameter (nm)')", "shows the 48Ti mass (fg)"),
    "samples mixed up": (BINS + "for s, name in zip(samples, samples[::-1]):\n    ax.hist(of(s), bins=bins, histtype='step', label=name)" + END,
                         "says Spiked_C, but it shows the particles of River_A"),
    "boxes mixed up": (BINS + "ax.boxplot([of(s) for s in samples], tick_labels=samples[::-1])" + MASS, "says Spiked_C, but it shows the particles of River_A"),
    "boxes of some": (BINS + "ax.boxplot([of(s).head(500) for s in samples], tick_labels=samples)" + MASS, "has 500 particles with 48Ti"),
    "some of the points": (BINS + "d = df.dropna(subset=[ti]).head(300)\nax.scatter(d[ti], d[col('size', 'Ti')])\n"
                                  "ax.set_xlabel('Ti mass (fg)'); ax.set_ylabel('Ti diameter (nm)')", "has 300 of the"),
    "means called medians": (BINS + "ax.bar(samples, [of(s).mean() for s in samples]); ax.set_ylabel('Median 48Ti mass (fg)')", "says medians, but it shows means"),
    "zeros in the median": (BINS + "ax.bar(samples, [df.loc[df['sample'] == s, ti].fillna(0).median() + 0.1 for s in samples]); "
                                   "ax.set_ylabel('Median 48Ti mass (fg)')", "finds other medians"),
}

OTHER = {
    "a picture": "fig, ax = plt.subplots()\nax.imshow(np.arange(9).reshape(3, 3))",
    "a sum": BINS + "ax.hist((df[ti] * 2 + df[col('mass_fg', 'Fe')]).dropna(), bins=30); ax.set_xlabel('2 Ti + Fe')",
    "other numbers": "fig, ax = plt.subplots()\nax.hist(np.arange(500) ** 0.5, bins=20)",
    "a curve": BINS + "x = np.linspace(0, 10, 50)\nax.plot(x, np.sin(x))",
    "a cumulative curve of some": BINS + "v = np.sort(of(samples[0])[:300])\nax.plot(v, np.arange(1, 301) / 300)" + END,
}


GROUPS = """group_of = {'River_A': 'River', 'River_B': 'River', 'Spiked_C': 'Spiked'}
group, mass = df['sample'].map(group_of), lambda e: col('mass_fg', e)
fig, ax = plt.subplots()
bins = np.logspace(-1, 2, 40)
"""
OVER = "\nax.set_xticks(range(len(e)), e, rotation=90); ax.set_yticks(range(len(e)), e); fig.colorbar(im, ax=ax, label='{}')"
PAIRS = GROUPS + "e = elements; h = np.column_stack([df[col('counts', x)].notna() for x in e]).astype(float)\n"
LEAD = GROUPS + "d = df[['mass_fg_206Pb', 'mass_fg_207Pb']].dropna(); a, b = np.log10(d.iloc[:, 0]), np.log10(d.iloc[:, 1])\n"
LEAD_TEXT = "\nax.set_xlabel('{0}206Pb mass (fg)'); ax.set_ylabel('{0}207Pb mass (fg)')"

MORE_RIGHT = {
    "shares by group": GROUPS + "for k in ('River', 'Spiked'):\n    v = df.loc[group == k, mass('Ti')].dropna()\n"
                                "    ax.hist(v, bins=bins, weights=np.full(len(v), 100 / len(v)), histtype='step', label=k)" + END,
    "medians by group": GROUPS + "ax.bar(['River', 'Spiked'], [df.loc[group == k, mass('Ti')].median() for k in ('River', 'Spiked')]); ax.set_ylabel('Median Ti mass (fg)')",
    "a ratio": GROUPS + "ax.hist(np.log10((df[mass('Ti')] / df[mass('Fe')]).dropna()), bins=40); ax.set_xlabel('log10 Ti/Fe mass ratio')",
    "medians of a ratio": GROUPS + "ax.bar(samples, [(df.loc[df['sample'] == s, mass('La')] / df.loc[df['sample'] == s, mass('Ce')]).median() for s in samples])\n"
                                   "ax.set_ylabel('Median La/Ce mass ratio')",
    "a map of shares": GROUPS + "e = elements[:6]\nim = ax.imshow([[100 * df.loc[df['sample'] == s, col('counts', x)].notna().mean() for s in samples] for x in e])\n"
                                "ax.set_xticks(range(3), samples); ax.set_yticks(range(6), e); fig.colorbar(im, ax=ax, label='% of particles')",
    "a map of pairs": PAIRS + "im = ax.imshow(h.T @ h)" + OVER.format('Particles'),
    "a map of shares of pairs": PAIRS + "im = ax.imshow(100 * (h.T @ h) / h.sum(0)[:, None])" + OVER.format('% of the row'),
    "a map of correlations": GROUPS + "e = ['48Ti', '56Fe', '206Pb', '207Pb']\nim = ax.imshow(np.log10(df[[mass(x) for x in e]]).corr())" + OVER.format('Pearson r'),
    "a mesh": GROUPS + "e = ['48Ti', '56Fe', '206Pb', '207Pb']\nax.pcolormesh(df[[mass(x) for x in e]].corr(method='spearman').to_numpy())\n"
                       "ax.set_xticks(np.arange(4) + 0.5, e); ax.set_yticks(np.arange(4) + 0.5, e)",
    "cumulative curves": GROUPS + "for s in samples:\n    v = np.sort(df.loc[df['sample'] == s, mass('Ti')].dropna())\n    ax.plot(v, np.arange(1, len(v) + 1) / len(v), label=s)" + END,
    "particles per second": GROUPS + "t = df.loc[(df['sample'] == 'River_B') & df[col('counts', 'Fe')].notna(), 't_start']\nn, edges = np.histogram(t, bins=np.arange(0, 61, 2))\n"
                                     "ax.step(edges[:-1], n / 2, where='post'); ax.set_title('River_B'); ax.set_xlabel('Time (s)'); ax.set_ylabel('Fe particles per second')",
    "a histogram of the time": GROUPS + "ax.hist(df.loc[df['sample'] == 'River_B', 't_start'], bins=60); ax.axvspan(20, 22, alpha=0.2)\nax.set_title('River_B'); ax.set_xlabel('Time (s)')",
    "a density": GROUPS + "v = np.log10(df[mass('Ti')].dropna()); x = np.linspace(v.min(), v.max(), 200)\nax.plot(x, stats.gaussian_kde(v)(x)); ax.set_xlabel('log10 Ti mass (fg)')",
    "three parts": "fig, ax = new_figure(projection='ternary')\nd = df[[col('mass_fg', x) for x in ('Ag', 'Au', 'Ti')]].dropna()\n"
                   "ax.scatter(d.iloc[:, 0], d.iloc[:, 1], d.iloc[:, 2]); ax.set_tlabel('Ag'); ax.set_llabel('Au'); ax.set_rlabel('Ti')",
    "a pie": GROUPS + "e = elements[:5]\nax.pie([df[col('counts', x)].notna().sum() for x in e], labels=e)",
    "stacked shares": GROUPS + "below = np.zeros(3)\nfor k in (1, 2, 3):\n    v = np.array([100 * (df.loc[df['sample'] == s, 'n_elements'].clip(upper=3) == k).mean() for s in samples])\n"
                               "    ax.bar(samples, v, bottom=below, label=str(k) if k < 3 else '3 or more'); below = below + v",
    "points over names": GROUPS + "for s in samples:\n    ax.scatter(['Ti', 'Fe'], [df.loc[df['sample'] == s, mass(x)].median() for x in ('Ti', 'Fe')], label=s)\nax.set_ylabel('Median mass (fg)')",
    "a function of the app": GROUPS + "c = co_occurrence().sort_values('ratio', ascending=False).head(6)\nax.barh([f'{a} + {b}' for a, b in zip(c['a'], c['b'])], c['ratio'])",
    "two quantities in bins": LEAD + "ax.hist2d(a, b, bins=20)" + LEAD_TEXT.format('log10 '),
    "points with their fit": LEAD + "r = linregress(a, b); x = np.logspace(-2, 1, 50)\nax.scatter(10 ** a, 10 ** b); ax.plot(x, 10 ** (r.intercept + r.slope * np.log10(x)))\n"
                                    "ax.set_xscale('log'); ax.set_yscale('log')" + LEAD_TEXT.format(''),
    "a filter that is told": GROUPS + "ax.hist(df.loc[(df[mass('Ti')] > 1) & (df['n_elements'] == 1), mass('Ti')], bins=bins)" + END
                             + "\nshows(ax, 'mass:Ti', where='mass:Ti > 1 and n_elements == 1')",
    "a formula that is told": GROUPS + "ax.hist((df[mass('Ti')] * 2 + df[mass('Fe')]).dropna(), bins=bins); ax.set_xlabel('2 Ti + Fe (fg)')\n"
                                       "shows(ax, '(mass:Ti * 2 + mass:Fe) * (mass:Ti > 0) * (mass:Fe > 0)')",
}

ENDS = {
    "SD of the runs": GROUPS + "v = np.array([(df['sample'] == s).sum() * per_ml_factor[s] for s in samples[:2]])\n"
                               "ax.bar(['River'], [v.mean()], yerr=[v.std(ddof=1)]); ax.set_ylabel('Particles per mL')",
    "quartiles": GROUPS + "for i, s in enumerate(samples):\n    q = df.loc[df['sample'] == s, mass('Ti')].quantile([0.25, 0.5, 0.75]).to_numpy()\n"
                          "    ax.errorbar(i, q[1], yerr=[[q[1] - q[0]], [q[2] - q[1]]], fmt='o')\nax.set_xticks(range(3), samples); ax.set_ylabel('Median Ti mass (fg)')",
    "median_ci_low": GROUPS + "c = compare_samples('Ti', 'mass_fg'); m = c['median']\n"
                              "ax.errorbar(range(3), m, yerr=[m - c['median_ci_low'], c['median_ci_high'] - m], fmt='o'); ax.set_xticks(range(3), c['sample'])",
}

MORE_WRONG = {
    "groups mixed up": (MORE_RIGHT["shares by group"].replace("label=k", "label={'River': 'Spiked', 'Spiked': 'River'}[k]"), "says Spiked, but it shows the particles of River"),
    "a ratio upside down": (GROUPS + "ax.hist(np.log10((df[mass('Fe')] / df[mass('Ti')]).dropna()), bins=40); ax.set_xlabel('log10 Ti/Fe mass ratio')", "says 48Ti/56Fe, but it shows 56Fe/48Ti"),
    "columns of a map mixed up": (MORE_RIGHT["a map of shares"].replace("range(3), samples)", "range(3), samples[::-1])"), "names are mixed up"),
    "shares of the other side": (MORE_RIGHT["a map of shares of pairs"].replace("h.sum(0)[:, None]", "h.sum(0)[None, :]"), "shares of the particles of the column"),
    "not per second": (MORE_RIGHT["particles per second"].replace("n / 2", "n"), "in steps of 2 s"),
    "corners mixed up": (MORE_RIGHT["three parts"].replace("set_tlabel('Ag'); ax.set_llabel('Au')", "set_tlabel('Au'); ax.set_llabel('Ag')"), "the points show 107Ag, 197Au, 48Ti"),
    "slices mixed up": (MORE_RIGHT["a pie"].replace("labels=e)", "labels=e[::-1])"), "names are mixed up"),
    "names of a function mixed up": (MORE_RIGHT["a function of the app"].replace("zip(c['a'], c['b'])", "zip(c['a'][::-1], c['b'][::-1])"), "names are mixed up"),
    "another filter than told": (MORE_RIGHT["a filter that is told"].replace("where='mass:Ti > 1 and n_elements == 1'", "where='mass:Ti > 2'"), "only the particles with mass:Ti > 2"),
    "small ones left out in silence": (GROUPS + "ax.hist(df.loc[df[mass('Ti')] > 1, mass('Ti')], bins=bins)" + END, "below about 1 are not in it"),
    "values changed first": (GROUPS + "df['mass_fg_48Ti'] = df['mass_fg_48Ti'] * 2\nax.bar(samples, [df.loc[df['sample'] == s, 'mass_fg_48Ti'].median() for s in samples])\n"
                                      "ax.set_ylabel('Median Ti mass (fg)')", "finds other medians"),
}
RIGHT.update(MORE_RIGHT)
WRONG.update(MORE_WRONG)


@pytest.fixture(scope="module")
def ds():
    context, _, limits = make_dataset()
    made = Dataset(context)
    made.set_limits(limits)
    return made


def checked(code, ds):
    """What the check says about the only figure of a code."""
    result = execute(code, ds)
    assert not result.error and len(result.figures) == 1, result.error
    check_result(code, result, ds)
    return result, result.figures[0]["check"]


@pytest.mark.parametrize("name", RIGHT)
def test_right_figures_are_found_right(name, ds):
    _, check = checked(RIGHT[name], ds)
    assert check["state"] == SAME, check["words"]
    assert check["figure"] is not None and check["png"].startswith(b"\x89PNG")


@pytest.mark.parametrize("name", WRONG)
def test_wrong_figures_are_found_wrong(name, ds):
    code, words = WRONG[name]
    _, check = checked(code, ds)
    assert check["state"] == DIFFERENT and words in check["words"], check["words"]
    assert check["figure"] is not None


@pytest.mark.parametrize("name", OTHER)
def test_what_cannot_be_worked_out_is_never_called_right(name, ds):
    _, check = checked(OTHER[name], ds)
    assert check["state"] == UNKNOWN and check["figure"] is None


def test_the_figure_of_the_app_has_all_particles(ds):
    _, check = checked(WRONG["small ones left out"][0], ds)
    [steps] = check["figure"].axes[0].patches
    assert steps.get_data().values.sum() == ds.df["mass_fg_48Ti"].notna().sum()
    _, check = checked(WRONG["means called medians"][0], ds)
    heights = [bar.get_height() for bar in check["figure"].axes[0].patches]
    assert heights == pytest.approx(ds.df.groupby("sample")["mass_fg_48Ti"].median()[ds.samples].tolist())


def test_particles_outside_the_bars_are_told(ds):
    _, check = checked(BINS + "ax.hist(df[col('size', 'Ti')].dropna(), bins=np.linspace(0, 80, 40)); ax.set_xlabel('Ti diameter (nm)')", ds)
    outside = int((ds.df["diameter_nm_48Ti"] > 80).sum())
    assert check["state"] == SAME and f"{outside:,} more are outside the axis" in check["words"]


def test_a_figure_with_a_part_that_cannot_be_checked(ds):
    code = "fig, (a, b) = plt.subplots(1, 2)\na.hist(df[col('mass_fg', 'Ti')].dropna(), bins=50); a.set_xlabel('Ti mass (fg)')\nb.imshow(np.arange(9).reshape(3, 3))"
    _, check = checked(code, ds)
    assert check["state"] == PART and "could not be checked" in check["words"]
    assert [text.get_text() for text in check["figure"].axes[1].texts] == ["Not checked"]


def test_the_values_do_not_come_from_the_table_of_the_code(ds):
    context, _, limits = make_dataset()
    changed = Dataset(context)
    changed.set_limits(limits)
    changed.df["mass_fg_48Ti"] *= 2
    _, check = checked(RIGHT["boxes"], changed)
    assert check["state"] == DIFFERENT
    values = Values(changed)
    assert np.array_equal(np.sort(values.of(("mass_fg", "48Ti"))[1]), np.sort(ds.df["mass_fg_48Ti"].dropna()))


def test_names_in_code_and_texts(ds):
    values = Values(ds)
    assert set(columns_in("x = df[col('size', 'Ti')]; y = df['mass_fg_56Fe']", values)) == {
        (quantity, label) for quantity in ("diameter_nm", "mass_fg") for label in ("48Ti", "56Fe")}
    assert {label for _, label in columns_in("for e in elements: pass", values)} == set(values.labels)
    assert flat("$^{48}$Ti") == flat("⁴⁸Ti") == "48Ti" and factor_in("Mass (ag)") == 1000.0
    assert values.isotopes_in("Fe mass in water") == ["56Fe"] and values.isotopes_in("As usual") == []
    assert values.name_in("River_A (GM 0.6 fg)") == "River_A" and values.name_in("Spiked") == "Spiked_C" and values.name_in("Lake") is None


def test_the_model_hears_of_it_and_private_names_stay_hidden(ds):
    private = PrivateDataset(ds, Names())
    result, check = checked(WRONG["samples mixed up"][0], private)
    assert "Sample 3, but it shows the particles of Sample 1" in check["words"]
    digest = result_digest(result)
    assert "NOT THE SAME" in digest and "River" not in digest
    shown = with_real_names(result, private._names).figures[0]["check"]
    assert "Spiked_C, but it shows the particles of River_A" in shown["words"]
    assert {text.get_text() for text in shown["figure"].axes[0].get_legend().get_texts()} == set(ds.samples)
    result, _ = checked(OTHER["a picture"], ds)
    assert "could not work out this figure" in result_digest(result)


def test_it_is_kept_with_the_conversation_and_in_the_report(ds):
    result, check = checked(RIGHT["boxes"], ds)
    figure = result.figures[0]
    record = plain({"kind": "figure", "png": figure["png"], "packed": figure["packed"], "title": "Ti", "check": record_check(check)})
    [again] = result_of([record]).figures
    assert again["check"]["words"] == check["words"] and len(again["check"]["figure"].axes) == 1
    page = build_html("Report", [record, {"kind": "figure", "png": b"", "title": "Old"}])
    assert "Checked: the same." in page and page.count("alt='check'") == 1
    assert result_of([{"kind": "figure", "title": "Old"}]).figures[0]["check"] is None


def test_the_widget(ds):
    app = QApplication.instance() or QApplication([])
    result, _ = checked(RIGHT["boxes"], ds)
    widget = figure_widget(result.figures[0])
    widget.resize(1000, 500)
    widget.show()
    app.processEvents()
    assert isinstance(widget, CheckedFigure) and SAID[SAME][0] in widget.line.label.text()
    assert widget._row.direction() == QBoxLayout.Direction.LeftToRight and widget.ours.isVisible()
    button = widget.line.buttons[HIDE]
    button.click()
    assert widget.ours.isHidden() and button.text() == SHOW
    button.click()
    assert not widget.ours.isHidden() and button.text() == HIDE
    widget.resize(600, 900)
    app.processEvents()
    assert widget._row.direction() == QBoxLayout.Direction.TopToBottom
    widget.apply_theme()
    result, _ = checked(OTHER["a picture"], ds)
    other = figure_widget(result.figures[0])
    assert other.ours is None and not other.line.buttons
    assert not isinstance(figure_widget({**result.figures[0], "check": None}), CheckedFigure)
    for one in (widget, other):
        one.close()
        one.deleteLater()


@pytest.mark.parametrize("name", ENDS)
def test_error_bars(name, ds):
    _, check = checked(ENDS[name], ds)
    assert check["state"] == SAME and "The error bars are right" in check["words"] and name in check["words"], check["words"]
    _, check = checked(ENDS[name].replace("yerr=[", "yerr=[3 * " if name == "SD of the runs" else "yerr=[1.5 * ").replace("[1.5 * [", "[[1.5 * "), ds)
    assert check["state"] == PART and "error bars" not in check["words"]


def test_a_code_cannot_change_the_values_of_the_app(ds):
    before = ds.df["mass_fg_48Ti"].sum()
    result = execute("df['mass_fg_48Ti'] = 1.0\ndf['kind'] = df['sample'].str[:5]\nfig, ax = plt.subplots()\nax.plot([1, 2, 3], [1, 2, 3])", ds)
    assert not result.error and ds.df["mass_fg_48Ti"].sum() == before
    assert "kind" in ds.df.columns, "what a code adds is there for the next one"
    assert result.groups == {"River": ("River_A", "River_B"), "Spike": ("Spiked_C",)}
    del ds.df["kind"]


def test_what_is_a_group():
    samples = ["a", "b", "c"]
    made = {"one": {"a": "x", "b": "x", "c": "y"}, "two": {"Blanks": ["a"], "Rest": ["b", "c"]}, "colors": {"a": "#ffffff", "b": "#000000"},
            "numbers": {"a": 1.5, "b": 2.5}, "other": {"x": 1}, "samples": samples}
    assert groups_in(made, samples) == {"x": ("a", "b"), "y": ("c",), "Blanks": ("a",), "Rest": ("b", "c")}


def test_what_the_model_is_asked(ds):
    right, _ = checked(RIGHT["boxes"], ds)
    wrong, _ = checked(WRONG["another isotope"][0], ds)
    other, _ = checked(OTHER["a picture"], ds)
    assert request(right.figures) == ""
    asked = request([*right.figures, *wrong.figures, *other.figures])
    assert "Figure 2 is NOT THE SAME" in asked and "Figure 3 could not be checked" in asked and "shows(ax" in asked and "Figure 1" not in asked
    told, check = checked(OTHER["a sum"] + "\nshows(ax, 'mass:Ti +* 2')", ds)
    assert check["state"] == UNKNOWN and check["problem"] and check["problem"] in request(told.figures)


def test_a_condition_for_each_isotope(ds):
    code = (GROUPS + "e = ['48Ti', '56Fe']\ncut = {'48Ti': 1.0, '56Fe': 0.5}\n"
            "ax.bar(e, [df.loc[df[mass(x)] > cut[x], mass(x)].median() for x in e]); ax.set_ylabel('Median mass (fg)')\n")
    _, check = checked(code + "shows(ax, stat='median', where={x: f'mass:{x} > {cut[x]}' for x in e})", ds)
    assert check["state"] == SAME and "mass:48Ti > 1.0; mass:56Fe > 0.5" in check["words"]
    _, check = checked(code, ds)
    assert check["state"] == DIFFERENT


def test_results_of_the_main_window(ds):
    """Means of the runs of a group, from the results for each sample."""
    rows = [{"sample": s, "run": s, "element": e, "mass_conc_ug_l": 0.1 * (i + 1) * (j + 2)} for i, s in enumerate(ds.samples) for j, e in enumerate(("48Ti", "56Fe"))]
    source = SimpleNamespace(summary=lambda: pd.DataFrame(rows), run_names=lambda: ds.samples)
    ds._acquisition, ds._acquisition_done, ds.check_values = source, True, None
    code = (GROUPS + "t = sample_summary(); t['kind'] = t['sample'].map(group_of); m = t.groupby(['kind', 'element'])['mass_conc_ug_l'].agg(['mean', 'std'])\n"
            "for i, k in enumerate(('River', 'Spiked')):\n    ax.bar(np.arange(2) + i * 0.3, m.loc[k, 'mean'], 0.3, yerr=m.loc[k, 'std'].fillna(0), label=k)\n"
            "ax.set_xticks([0.15, 1.15], ['48Ti', '56Fe']); ax.set_ylabel('Mass concentration (µg/L)')")
    try:
        _, check = checked(code, ds)
        assert check["state"] in (SAME, PART) and "mass concentrations (µg/L) of the results of the main window" in check["words"]
        _, check = checked(code.replace("['48Ti', '56Fe'])", "['56Fe', '48Ti'])"), ds)
        assert check["state"] == DIFFERENT and "names are mixed up" in check["words"]
    finally:
        ds._acquisition, ds.check_values = None, None


def test_the_volume_of_samples_that_a_node_put_together():
    context, _, _ = make_dataset()
    together = {**context, "type": "sample_data", "sample_name": "Summed", "concentration_meta": {"Summed": {"volume_ml": 1.5, "dilution_factor": 10.0}}}
    del together["sample_names"]
    window = SimpleNamespace(effective_volume_ml=lambda sample: 0.5, get_sample_dilution=lambda sample: 10.0)
    factors = Dataset(together, window).per_ml_factor()
    assert [factors[sample] for sample in ("River_A", "River_B", "Spiked_C")] == [20.0] * 3
    assert "River_A" not in Dataset(together).per_ml_factor()
