"""How many clusters fit best, from the score of each number of clusters."""

from __future__ import annotations

import numpy as np

from results.cluster.metrics import METRIC_REGISTRY

K_RULE_USUAL = "Each metric's usual rule"


K_RULE_ELBOW = 'Elbow on every metric'


K_RULE_OPTIONS = [K_RULE_USUAL, K_RULE_ELBOW]
"""How each metric picks its K from a score curve.

``K_RULE_USUAL`` follows the metric registry: the highest score for
higher-is-better indices, the lowest for lower-is-better ones, and the elbow
for Calinski-Harabasz. ``K_RULE_ELBOW`` takes the elbow (Kneedle) of every
curve: the K after which more clusters stop improving the score much. On the
Combo_mass benchmark sweeps the usual rule found the true K more often overall,
while the elbow did better with five or more true groups and cannot pick the
first or last K tried.
"""


def kneedle_k(k_vals, scores):
    """Kneedle: the K at the elbow of a score curve.

    Both axes are scaled to [0, 1] and the K furthest from the straight line
    joining the first and last points is returned. Flipping the curve upside
    down gives the same K, so it serves higher- and lower-is-better scores
    alike. A flat curve returns the first K.

    Args:
        k_vals (list[int]): K values, ascending.
        scores (list[float]): Score at each K.

    Returns:
        int: The elbow K.
    """
    k = np.array(k_vals, dtype=float)
    v = np.array(scores, dtype=float)
    if len(k) < 3:
        return k_vals[0]
    k_n = (k - k.min()) / max(k.max() - k.min(), 1e-10)
    v_n = (v - v.min()) / max(v.max() - v.min(), 1e-10)
    p1, p2 = np.array([k_n[0], v_n[0]]), np.array([k_n[-1], v_n[-1]])
    d = p2 - p1
    dists = np.abs(
        d[1] * k_n - d[0] * v_n + p2[0] * p1[1] - p2[1] * p1[0]
    ) / (np.linalg.norm(d) + 1e-10)
    return k_vals[int(np.argmax(dists))]


def metric_rule(metric, k_rule=K_RULE_USUAL):
    """Return the rule a metric picks its K by: ``'max'``, ``'min'`` or ``'elbow'``.

    Args:
        metric (str): Metric name from :data:`METRIC_REGISTRY`.
        k_rule (str): One of :data:`K_RULE_OPTIONS`.

    Returns:
        str: The rule.
    """
    if k_rule == K_RULE_ELBOW:
        return 'elbow'
    return METRIC_REGISTRY[metric]['rule']


def rule_words(metric, k_rule=K_RULE_USUAL):
    """Return how a metric's pick is described to the user.

    Args:
        metric (str): Metric name.
        k_rule (str): One of :data:`K_RULE_OPTIONS`.

    Returns:
        str: ``'highest'``, ``'lowest'`` or ``'elbow'``.
    """
    return {'max': 'highest', 'min': 'lowest'}.get(metric_rule(metric, k_rule), 'elbow')


def metric_pick_k(k_vals, scores, metric, k_rule=K_RULE_USUAL):
    """Return the K one algorithm's curve picks for one metric.

    Args:
        k_vals (list[int]): K values, ascending.
        scores (list[float]): The metric at each K.
        metric (str): Metric name from :data:`METRIC_REGISTRY`.
        k_rule (str): One of :data:`K_RULE_OPTIONS`.

    Returns:
        int: The picked K.
    """
    rule = metric_rule(metric, k_rule)
    direction = METRIC_REGISTRY[metric]['direction']
    if rule == 'elbow' and len(scores) >= 3:
        return int(kneedle_k(k_vals, scores))
    if rule == 'min' or (rule == 'elbow' and direction == 'min'):
        return int(k_vals[int(np.argmin(scores))])
    return int(k_vals[int(np.argmax(scores))])


def vote_optimal_per_metric(eval_results, enabled_metrics=None,
                             k_rule=K_RULE_USUAL):
    """Select an optimal K per metric by voting across algorithms.

    Generic replacement for the previously hard-coded three-metric blocks. For
    each enabled metric every algorithm casts one vote for the K it prefers
    under that metric's selection rule:

      * ``rule == 'max'``   → the K with the largest score (e.g. Silhouette,
        PBM, Dunn-Symmetric).
      * ``rule == 'min'``   → the K with the smallest score (e.g.
        Davies-Bouldin, Xie-Beni, S_Dbw).
      * ``rule == 'elbow'`` → the knee of the score curve from :func:`kneedle_k`
        (e.g. Calinski-Harabasz, which tends to rise monotonically with K);
        falls back to the ``direction`` extremum when fewer than three K values
        are available.

    Ties on votes are broken by the best mean score across algorithms at the
    tied K's, where "best" follows the metric ``direction``. This mirrors the
    consensus-plus-tiebreak procedure recommended for selecting cluster
    validity indices in Ikotun, Habyarimana & Ezugwu (*Heliyon* 11, 2025,
    e41953).

    Args:
        eval_results (dict): ``{algo: {'k_values': [...], '<key>': [...], ...}}``.
        enabled_metrics (list|None): Metric names to consider; defaults to all
            metrics present in the registry.
        k_rule (str): One of :data:`K_RULE_OPTIONS`; with ``K_RULE_ELBOW``
            every metric uses the elbow instead of its registry rule.

    Returns:
        tuple:
            * ``dict`` ``{metric: optimal_k}`` for every metric that could
              decide a K.
            * ``dict`` ``{metric: {k: [scores...]}}`` of the per-K score lists,
              kept so callers can reuse them for the best-algorithm lookup.
    """
    if enabled_metrics is None:
        enabled_metrics = list(METRIC_REGISTRY.keys())

    votes = {m: {} for m in enabled_metrics}
    scores_at_k = {m: {} for m in enabled_metrics}

    for algo, res in eval_results.items():
        k_vals = res.get('k_values', [])
        if not k_vals:
            continue
        for metric in enabled_metrics:
            spec = METRIC_REGISTRY[metric]
            scores = res.get(spec['key'], [])
            if not scores or len(scores) != len(k_vals):
                continue
            best = metric_pick_k(k_vals, scores, metric, k_rule)
            votes[metric][best] = votes[metric].get(best, 0) + 1
            for k, s in zip(k_vals, scores):
                scores_at_k[metric].setdefault(k, []).append(s)

    out = {}
    for metric in enabled_metrics:
        mv = votes[metric]
        if not mv:
            continue
        max_v = max(mv.values())
        tied = [k for k, v in mv.items() if v == max_v]
        if len(tied) == 1:
            out[metric] = int(tied[0])
            continue
        sk = scores_at_k[metric]
        if METRIC_REGISTRY[metric]['direction'] == 'min':
            out[metric] = int(min(
                tied, key=lambda k: np.mean(sk.get(k, [np.inf]))))
        else:
            out[metric] = int(max(
                tied, key=lambda k: np.mean(sk.get(k, [-np.inf]))))
    return out, scores_at_k


NEAR_THE_END = 1
"""How close to the largest tested number a best score may be before the best number is called unclear."""


SURE = 0.7
"""Share of the repeats that must pick a number before it is called sure."""


REPEATS = 10
"""How often the particles are drawn again unless another number is set: a quick check."""

MANY_REPEATS = 50
"""Repeats from which the words about a number are certain; good for a paper."""


def _said_again(number, again, at_the_end) -> str:
    """What the bootstrap says about a number, for :func:`why_this_number`."""
    share = again.get("distribution", {}).get(number, 0) / again["n"]
    most = max(again["distribution"], key=again["distribution"].get, default=number)
    if share < SURE:
        verdict = "This number is not sure" + (f", {most} was picked more often." if most != number else ".")
    elif at_the_end:
        verdict = "Only because more groups always score better here."
    else:
        verdict = "This number is sure." if again["n"] >= MANY_REPEATS else "This number looks sure."
    return f"Bootstrap: the particles were drawn again {again['n']} times, and {number} was the best in {share:.0%}. {verdict}"


def why_this_number(picks, chosen, results, again=None) -> tuple[str, str]:
    """Why a number of groups is suggested, in words.

    Args:
        picks (dict[str, int]): Score -> the number it picks.
        chosen (str | None): The score that decides.
        results (dict): ``{algorithm: {'k_values': [...], ...}}``.
        again (dict | None): What the deciding score picks when the particles are drawn again: ``distribution``
            (``{number: times}``) and ``n``, from "Bootstrap K".

    Returns:
        tuple[str, str]: The sentence in bold and those after it; empty when nothing was tested.
    """
    if not picks or chosen not in picks:
        return "", ""
    number = picks[chosen]
    others = [(metric, pick) for metric, pick in picks.items() if metric != chosen]
    same = [metric for metric, pick in others if pick == number]
    apart = [f"{metric} says {pick}" for metric, pick in others if pick != number]
    rest = []
    if same:
        rest.append(f"{' and '.join(same)} say{'s' if len(same) == 1 else ''} the same.")
    if apart:
        rest.append(f"{', '.join(apart)}." + ("" if same else " The scores do not agree, so look at the groups yourself."))
    largest = max((max(one["k_values"]) for one in results.values() if one.get("k_values")), default=0)
    at_the_end = bool(largest) and number >= largest - NEAR_THE_END
    if at_the_end:
        rest.append(f"The score was still getting better at the largest numbers tested (up to {largest}), so there is no "
                    "clear best one. Fewer groups can be easier to understand.")
    if again and again.get("n"):
        rest.append(_said_again(number, again, at_the_end))
    return f"{number} groups have the best {chosen} score.", " ".join(rest)


DEFAULT_K_RANGE = list(range(2, 16))
