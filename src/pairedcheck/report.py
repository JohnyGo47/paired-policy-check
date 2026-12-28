"""Summaries with separate denominators and inspectable exclusions."""
from collections import Counter
import csv
from decimal import Decimal as D
import json


def fraction(a, n):
    return f"{a}/{n}" if n else None


def bounds(rows, count):
    if not count:
        return None
    lo = sum(r["switch"] == "yes" for r in rows)
    hi = count - sum(r["switch"] == "no" for r in rows)
    return [fraction(lo, count), fraction(hi, count)]


def mean(values):
    return sum(values, D(0))/len(values) if values else None


def summarize(rows, planned):
    matched = [r for r in rows if r["status"] in ("conditional", "confirmed")]
    strict = [r for r in matched if r["status"] == "confirmed"]
    changed = [r for r in matched if r["switch"] == "yes"]
    n = len(matched)
    outcomes = Counter(r["outcome"] for r in matched)
    deltas = [r["delta"] for r in matched if "delta" in r]
    intervals = [r for r in matched if "delta_low" in r]
    gains = [d for d in deltas if d > 0]
    losses = [-d for d in deltas if d < 0]
    pooling = [r for r in matched if "pooled_display_switch" in r
               and "plugin_first" in r and r["plugin_first"] is not None]
    return dict(pool_comparisons=len(pooling),
                pool_changes_choice=sum(r["pool_first"] != r["plugin_first"] for r in pooling),
                pool_changes_switch_count=sum((r["plugin_first"] == r["target_first"]) !=
                                              (r["pool_first"] == r["target_first"]) for r in pooling),
                displayed_top_ties=sum(r.get("tie_mode") in ("unknown_order", "disjoint_tops",
                    "order_only", "tie_sensitive", "same_choice_with_tie") for r in matched),
                switched_within_threshold=sum(r.get("magnitude_vs_threshold")=="within" for r in changed),
                planned=planned, found=sum(r["found"] for r in rows),
                matched=n, confirmed=len(strict), conditional=n-len(strict),
                excluded=len(rows)-n, exclusions=dict(Counter(r["reason"] for r in rows if "reason" in r)),
                switches=len(changed), same=sum(r["switch"] == "no" for r in matched),
                unknown_choice=sum(r["switch"] == "unknown" for r in matched),
                switch_fraction_matched=fraction(len(changed), n),
                better=outcomes["better"], worse=outcomes["worse"],
                equal_switch=outcomes["equal_switch"], unresolved=outcomes["unresolved"],
                switched_unknown_benefit=sum(r["outcome"] == "unresolved" for r in changed),
                better_among_switches=fraction(outcomes["better"], len(changed)),
                matched_bounds=bounds(matched, n), planned_bounds=bounds(matched, planned),
                planned_strict_bounds=bounds(strict, planned),
                exact_delta_count=len(deltas), sum_exact_delta=sum(deltas) if deltas else None,
                mean_exact_delta=mean(deltas), mean_gain=mean(gains), mean_loss=mean(losses),
                gain_count=len(gains), loss_count=len(losses), bounded_delta_count=len(intervals),
                sum_delta_bounds=[sum(r[name] for r in intervals) for name in ("delta_low", "delta_high")]
                if intervals else None,
                minimum_plugin_gap=min((r["plugin_gap"] for r in matched if "plugin_gap" in r), default=None),
                minimum_target_gap=min((r["target_gap"] for r in matched if "target_gap" in r), default=None))


def fmt(x):
    if x is None:
        return "unavailable"
    if isinstance(x, list):
        return " to ".join(fmt(t) for t in x)
    if isinstance(x, D):
        return f"{x:.8g}"
    return str(x)


def report(doc):
    s, cfg = doc["summary"], doc["settings"]
    title = "Paired policy check" + (" | SYNTHETIC" if cfg["synthetic"] else "")
    lines = [title, "=" * len(title), "",
             f"Plug-in vs {cfg['variant']} | {doc['format']} | " + " / ".join(doc["stratum"]),
             f"Unit: one full dgp leaf. Tool {doc['version']}. See audit.json for settings and evidence gaps.",
             "", "Coverage",
             f"Planned {fmt(s['planned'])} | found {s['found']} | matched {s['matched']} | excluded {s['excluded']}",
             f"Matched by supplied provenance {s['confirmed']} | conditional {s['conditional']}",
             "", "Choice and value on matched leaves (includes conditional matches)",
             f"Definite switches {fmt(s['switch_fraction_matched'])} | same {s['same']} | unknown choice {s['unknown_choice']}",
             f"Better {s['better']} | worse {s['worse']} | equal-value switch {s['equal_switch']} | unresolved {s['unresolved']}",
             f"Better among switches {fmt(s['better_among_switches'])} | switches with unknown benefit {s['switched_unknown_benefit']}",
             f"Switch bounds among matches: {fmt(s['matched_bounds'])}",
             f"Switch bounds over the plan with conditional matches: {fmt(s['planned_bounds'])}",
             f"Switch bounds over the plan using attested matches only: {fmt(s['planned_strict_bounds'])}",
             "", "Reference value change (target minus plug-in)",
             f"Exact subset n={s['exact_delta_count']}: sum {fmt(s['sum_exact_delta'])}, mean {fmt(s['mean_exact_delta'])}",
             f"Mean gain {fmt(s['mean_gain'])} (n={s['gain_count']}) | mean loss magnitude {fmt(s['mean_loss'])} (n={s['loss_count']})",
             f"Sum bounds on {s['bounded_delta_count']} leaves with numeric bounds: {fmt(s['sum_delta_bounds'])}",
             f"Smallest displayed gaps: plug-in {fmt(s['minimum_plugin_gap'])}, target {fmt(s['minimum_target_gap'])}",
             "", "Sensitivity checks",
             f"Displayed top ties {s['displayed_top_ties']} | order attested {cfg['ordered']}",
             f"Error radii: score {cfg['score_error']}, reference {cfg['gold_error']}, loss {cfg['loss_error']}",
             f"Switches certified within {cfg['practical']} reference units: {s['switched_within_threshold']}",
             f"Displayed pool vs linked baseline: {s['pool_comparisons']} comparable first choices, "
             f"{s['pool_changes_choice']} different IDs, {s['pool_changes_switch_count']} different switch flags",
             "", "Interpretation"]
    if not s["matched"]:
        lines.append("No usable pairs. The counts give no evidence of an effect or its absence.")
    if s["conditional"]:
        lines.append("Conditional rows assume matching unverified task fields and complete candidates.")
    if any("bad_gold_ids" in r or "missing_gold_ids" in r or r.get("reference_conflict")
           for r in doc["leaves"]):
        lines.append("Reference issues detected. Choice uses scores before upstream finite-gold filtering.")
    lines.extend([
        "Confirmed means consistent with supplied declarations. Labels cannot authenticate a run.",
        "Values use a common reference where available. Inspect notes for missing or conflicting gold.",
        "Top sets, pooled diagnostics and gaps use displayed scores. Switches allow the configured errors.",
        "Bounds are deterministic, not confidence intervals. Leaves can be dependent.",
        "The whole estimation pipeline can change weights. No clinical or isolated correction effect follows.",
        "Check audit.json before interpreting results. No link to a published figure is assumed."])
    if s["exclusions"]:
        lines.extend(["", "Excluded leaves"])
        lines.extend(f"{n} x {reason}" for reason, n in sorted(s["exclusions"].items()))
    return "\n".join(lines) + "\n"


def dump(obj):
    return json.dumps(obj, default=str, sort_keys=True, allow_nan=False, ensure_ascii=True)


def write_results(dest, doc):
    # A fresh directory prevents clobbering inputs or mixing two analyses.
    dest.mkdir(parents=True, exist_ok=False)
    with (dest/"audit.json").open("x", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=2, default=str, sort_keys=True, allow_nan=False)
        f.write("\n")
    keys = ["dgp", "status", "reason", "switch", "outcome", "benefit",
            "delta", "delta_low", "delta_high", "plugin_gap", "target_gap"]
    keys += sorted(set().union(*(r.keys() for r in doc["leaves"])) - set(keys))
    with (dest/"leaves.csv").open("x", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, keys, lineterminator="\n")
        w.writeheader()
        for row in doc["leaves"]:
            w.writerow({k: dump(v) if isinstance(v, (list, dict)) else v for k, v in row.items()})
    (dest/"report.txt").write_text(report(doc), encoding="utf-8", newline="\n")
