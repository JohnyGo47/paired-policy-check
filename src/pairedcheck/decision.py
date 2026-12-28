"""Finite candidate sets, first maxima, and bounded score perturbations."""
from decimal import Decimal as D
from itertools import product


def leaders(scores):
    best = max(scores.values())
    return [key for key, value in scores.items() if value == best]


def gap(scores):
    values = sorted(scores.values(), reverse=True)
    return values[0] - values[1]


def possible(ranges, ordered=False):
    """Possible winners of a Cartesian product of closed score intervals.

    For a fixed i the best case is i at its upper endpoint and every
    rival at its lower endpoint. Earlier rows must be strictly beaten
    when deterministic first-maximum order is known.
    """
    keys = list(ranges)
    return sorted(i for p, i in enumerate(keys)
                  if all(i == j or (ranges[i][1] > ranges[j][0]
                                    if ordered and k < p
                                    else ranges[i][1] >= ranges[j][0])
                         for k, j in enumerate(keys)))


def only(xs):
    return xs[0] if len(xs) == 1 else None


def distinct(a, b):
    return "yes" if a != b else "no"


def recorded(a, b, ordered, target_ordered=None):
    u, v = leaders(a), leaders(b)
    if target_ordered is None:
        target_ordered = ordered
    p = u[0] if ordered else only(u)
    c = v[0] if target_ordered else only(v)
    tie = len(u) > 1 or len(v) > 1
    if not tie:
        how = "unique"
    elif set(u).isdisjoint(v):
        how = "disjoint_tops"
    elif p is None or c is None:
        how = "unknown_order"
    elif p != c and set(u) == set(v):
        how = "order_only"
    elif p != c:
        how = "tie_sensitive"
    else:
        how = "same_choice_with_tie"
    return dict(plugin_top=sorted(u), target_top=sorted(v), plugin_first=p, target_first=c,
                top_set_change=distinct(set(u), set(v)),
                unique_change="not_both_unique" if tie else distinct(p, c),
                tie_mode=how, plugin_gap=gap(a), target_gap=gap(b))


def effects(left, right, ref, radius, practical):
    """Compare all feasible ID pairs. A missing reference need not hide a switch."""
    same = bool(set(left) & set(right))
    different = len(set(left) | set(right)) > 1
    switch = "yes" if not same else ("unknown" if different else "no")
    out = dict(plugin_possible=left, target_possible=right, switch=switch,
               outcome="unchanged" if switch == "no" else "unresolved",
               benefit="unknown")
    if not different:
        out.update(delta_low=D(0), delta_high=D(0), delta=D(0), benefit="equal")
        return out
    if not all(i in ref for i in left + right):
        return out
    intervals = [(ref[j] - ref[i] - 2 * radius, ref[j] - ref[i] + 2 * radius)
                 if i != j else (D(0), D(0)) for i, j in product(left, right)]
    lo, hi = min(a for a, b in intervals), max(b for a, b in intervals)
    out.update(delta_low=lo, delta_high=hi)
    if lo == hi:
        out["delta"] = lo
    sign = "better" if lo > 0 else "worse" if hi < 0 else "equal" if lo == hi else "unknown"
    out["benefit"] = sign
    if switch == "yes" and sign != "unknown":
        out["outcome"] = "equal_switch" if sign == "equal" else sign
    size = "uncertain"
    if lo > practical or hi < -practical:
        size = "above"
    elif max(abs(lo), abs(hi)) <= practical:
        size = "within"
    out["magnitude_vs_threshold"] = size
    return out


def evaluate(x, y, gold, opt, *, anonymous=False):
    """Each mapping holds all copies per ID. Anonymous copies have lost pass labels."""
    eps = opt.score_error
    out = {}
    if not anonymous or all(min(v) == max(v) for v in x.values()):
        a = {i: v[0] for i, v in x.items()}
        b = {i: v[0] for i, v in y.items()}
        out.update(recorded(a, b, opt.ordered and not anonymous, opt.ordered))
        # These are descriptive diagnostics at the displayed values.
        if set(gold) == set(a) and out["plugin_first"] and out["target_first"]:
            best = max(gold.values())
            out.update(recorded_plugin_regret=best - gold[out["plugin_first"]],
                       recorded_target_regret=best - gold[out["target_first"]])
    else:
        out["tie_mode"] = "pass_labels_lost"
    def ids(values, ordered):
        return possible({k: (min(v) - eps, max(v) + eps) for k, v in values.items()}, ordered)
    left = ids(x, opt.ordered and not anonymous)
    right = ids(y, opt.ordered)
    out.update(effects(left, right, gold, opt.gold_error, opt.practical))
    return out


def loss_only(p, c, error, unique, scale=None, normalized=False):
    """Use a shared positive scale only. Normalized-only differences keep their sign."""
    factor = scale if normalized and scale is not None else D(1)
    lo, hi = (p-c-2*error)*factor, (p-c+2*error)*factor
    sign = "better" if lo > 0 else "worse" if hi < 0 else "equal" if lo == hi else "unknown"
    switch = ("yes" if sign in ("better", "worse") else
              "no" if sign == "equal" and unique else "unknown")
    result = dict(switch=switch, benefit=sign,
                  outcome=sign if switch == "yes" else "unchanged" if switch == "no" else "unresolved")
    if normalized and scale is None:
        result.update(normalized_low=lo, normalized_high=hi)
    else:
        result.update(delta_low=lo, delta_high=hi)
        if lo == hi:
            result["delta"] = lo
    return result
