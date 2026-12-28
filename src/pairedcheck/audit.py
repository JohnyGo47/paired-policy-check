"""Check comparability before aggregating any switch count."""
from collections import Counter, defaultdict
from decimal import Decimal as D
import json

from .decision import evaluate, leaders, loss_only, possible
from .inputs import (METHODS, Reject, decimal, ident, metadata, natural,
                     provenance, require)


def numbers(rows, name, minimum=None):
    values = [r[name] for r in rows if r.get(name)]
    if minimum is None:
        return {decimal(v, name) for v in values}
    return {natural(v, name, minimum) for v in values}


def select(rows, raw, source, variant):
    baseline, target, pool, gold = [], [], [], []
    for r in rows:
        if raw:
            s, g = ident(r["source"]), ident(r["group"])
            if g == "gold":
                require(s == "gold", "Invalid gold source")
                gold.append(r)
            elif g == "plugin":
                require(s in METHODS[:-1], "Unknown plug-in source")
                pool.append(r)
                if s == source:
                    baseline.append(r)
            elif g == "posterior":
                require(s in METHODS[:-1], "Unknown posterior source")
                if s == variant:
                    target.append(r)
            elif g == "boot_total":
                require(s == "boot_total", "Invalid boot_total source")
                if variant == "boot_total":
                    target.append(r)
            else:
                raise Reject("Unknown group")
        elif ident(r["variant"]) == "plugin":
            baseline.append(r)
            pool.append(r)
        elif r["variant"] == variant:
            target.append(r)
    return baseline, target, pool, gold


def grouped(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[ident(r["policy_id"])].append(r)
    return groups


def pooled(pool, raw, ids, out, opt):
    """Reconstruct only the displayed, finite-row plug-in summary diagnostic."""
    by_pass = defaultdict(dict)
    valid = []
    ambiguous = set()
    for r in pool:
        s = r["source"] if raw else "anonymous"
        key = ident(r["policy_id"])
        values = by_pass[s]
        try:
            m = decimal(r["mean"])
            if key in values and values[key] != m:
                ambiguous.add(s)
            values[key] = m
            g = decimal(r.get("gold"))
            valid.append((key, m, g))
        except Reject:
            out["pool_filtered"] = out.get("pool_filtered", 0) + 1
    out["plugin_counts"] = dict(sorted(Counter(i for i, m, g in valid).items()))
    if raw:
        tops, incomplete = {}, {}
        for s, values in sorted(by_pass.items()):
            if set(values) != ids or s in ambiguous:
                incomplete[s] = dict(missing=sorted(ids - set(values)), extra=sorted(set(values)-ids),
                                     ambiguous=s in ambiguous)
            elif values:
                tops[s] = sorted(leaders(values))
        out.update(pass_tops=tops, incomplete_passes=incomplete)
        vectors = [by_pass[s] for s in tops]
        if len(vectors) > 1:
            out["across_passes"] = ("identical" if all(v == vectors[0] for v in vectors)
                                    else "same_top" if len({tuple(t) for t in tops.values()}) == 1
                                    else "different_top")
            mins = {i: min(v[i] for v in vectors) for i in ids}
            maxs = {i: max(v[i] for v in vectors) for i in ids}
            out["unlinked_possible"] = possible({i: (mins[i], maxs[i]) for i in ids})
    out["pool_rows"] = len(valid)
    if valid:
        best = max(m for i, m, g in valid)
        tops = [i for i, m, g in valid if m == best]
        out["pool_top"] = sorted(set(tops))
        out["pool_first"] = tops[0] if opt.ordered or len(set(tops)) == 1 else None
        out["pool_complete_ids"] = {i for i, m, g in valid} == ids
        out["pool_uneven"] = len({out["plugin_counts"].get(i, 0) for i in ids}) > 1
        out["pool_span"] = max(g for i, m, g in valid) - sum(g for i, m, g in valid)/len(valid)


def scores(groups, many, out, label):
    vals = {}
    duplicates = 0
    for i, items in groups.items():
        values = [decimal(r["mean"], label+" mean") for r in items]
        if not many and len(items) > 1:
            require(all(r == items[0] for r in items), "Conflicting duplicate: "+label+" ID "+i)
            duplicates += len(items)-1
        vals[i] = values if many else values[:1]
    if duplicates:
        out["notes"].append(f"Collapsed {duplicates} identical {label} rows")
    return vals


def common_fields(rows, cfg, out):
    # Reject contradictory provenance when users add metadata to native files.
    for name in ("run", "run_id", "version", "experiment_version", "split", "split_id",
                 "sample_id_hash", "split_hash", "seed", "reward", "score", "costs",
                 "policy_set", "policy_set_id", "policy_file_hash", "model", "initial_state",
                 "reference_id", "gold_id", "dgp_id", "initial", "missing_rate",
                 "policy_hash", "policy_definition", "features", "action", "n_acquired"):
        per_id = name in ("policy_hash", "policy_definition", "features", "action", "n_acquired")
        if name not in rows[0]:
            continue
        blocks = grouped(rows).values() if per_id and "policy_id" in rows[0] else [rows]
        for block in blocks:
            # An empty panel list is meaningful in the native CSV.
            allow_empty = name in ("features", "action", "initial")
            values = {r[name] for r in block if r[name] or allow_empty}
            if name == "n_acquired":
                values = {natural(v, name) for v in values}
            if name == "missing_rate":
                values = {decimal(v, name) for v in values}
            if name in ("gold_id", "reference_id") and len(values) > 1:
                out["reference_conflict"] = True
                out["notes"].append("Inconsistent "+name)
                continue
            require(len(values) <= 1, "Mixed "+name)
            if values and cfg.get(name) is not None and not per_id and name != "initial":
                want = decimal(cfg[name], name) if name == "missing_rate" else str(cfg[name])
                require(values == {want}, name+" vs config")
            if values and not allow_empty and not all(r[name] for r in block):
                out["notes"].append("Partial metadata: "+name)


def check_metadata(rows, cfg, setup, out):
    for name in ("n_train", "n_eval"):
        values = numbers(rows, name, 1)
        require(len(values) <= 1, "Conflicting " + name)
        if not values or not all(r.get(name) for r in rows):
            out["notes"].append("Missing " + name)
        if values:
            out[name] = next(iter(values))
    for name in ("initial", "dgp_id"):
        values = {r[name] for r in rows if r.get(name)}
        require(len(values) <= 1, "Conflicting " + name)
        want = cfg.get(name) if name == "dgp_id" else setup.get("initial_acquire_groups")
        if values and want is not None:
            require(values == {str(want)}, name+" vs metadata")
    for i, block in grouped(rows).items():
        for name, minimum in (("n_on_path", 0), ("n_mismatch", 0), ("n_rollouts", None),
                              ("n_steps", None), ("ess_weight", None),
                              ("mean_ratio", None), ("propensity_value", None)):
            v = numbers(block, name, minimum)
            require(len(v) <= 1, "Inconsistent "+name+" for "+i)
            if v and name == "n_rollouts":
                require(min(v) > 0, "Nonpositive rollout count")
                if "rollouts" in cfg and min(v) != cfg["rollouts"]:
                    out["notes"].append("Observed rollout average differs from plan for "+i)
            if v and name in ("n_on_path", "ess_weight") and block[0]["estimator"] == "hajek":
                require(min(v) > 0, "No positive support for finite Hajek point: "+i, "insufficient")
            if v and name == "n_on_path" and "n_eval" in out:
                require(max(v) <= out["n_eval"], "n_on_path exceeds n_eval")
            if v and name == "n_mismatch" and max(v) > 0:
                out["notes"].append("Availability mismatch flagged for "+i)
    for r in rows:
        if r.get("n_draws"):
            count = natural(r["n_draws"], "n_draws", 1)
            if r.get("group") in ("plugin", "boot_total"):
                require(count == 1, "Unexpected point draw count")
            elif r.get("group") == "posterior" and r.get("source") != "boot" and cfg.get("K"):
                if count != cfg["K"]:
                    out["notes"].append("Posterior draw count differs from K")


def references(rows, ids, out):
    if out.get("reference_conflict"):
        return {}
    values = {}
    bad, missing = set(), set()
    for r in rows:
        i = ident(r["policy_id"])
        if i not in ids:
            continue
        try:
            g = decimal(r.get("gold"), "gold")
            if r.get("group") == "gold" and decimal(r.get("mean")) != g:
                bad.add(i)
        except Reject:
            missing.add(i)
            continue
        if i in values and values[i] != g:
            bad.add(i)
        values[i] = g
    if bad:
        out["bad_gold_ids"] = sorted(bad)
        out["notes"].append("Conflicting gold. No common-reference claim")
        return {}
    if missing:
        out["missing_gold_ids"] = sorted(missing)
        for i in missing:
            values.pop(i, None)
    return values


def support(values, n, error, normalized):
    """Necessary conditions for two losses from one retained candidate vector."""
    # The sum over ALL n normalized regrets is n. At least one is zero.
    # Allow small floating export noise only for the scale calculation.
    slack = D("1e-9") * n if normalized else D(0)
    (a, b), (c, d) = [(max(D(0), v-error), v+error) for v in values]
    if normalized:
        require(max(a, c) <= n + slack, "Normalized loss exceeds policy count")
        if n == 2:
            for lo, hi in ((a, b), (c, d)):
                require(lo == 0 or lo-slack <= n <= hi+slack,
                        "Two candidates require normalized loss zero or two")
    if b < c or d < a:
        if a > 0 and c > 0:
            require(n >= 3, "Two different positive losses need at least three policies")
            if normalized and n == 3:
                require(b+d+slack >= n, "Two distinct positive losses must exhaust three-policy total")
        if normalized:
            require(a+c <= n+slack, "Distinct losses exceed common normalized total")


def check_scale(raw, norm, span, error):
    """Require overlapping intervals for the scale, even with raw rounding."""
    if error == 0:
        require((raw[0] == raw[1]) == (norm[0] == norm[1]),
                "Raw and normalized losses disagree on equality")
        require(all((x == 0) == (y == 0) for x, y in zip(raw, norm)),
                "Conflicting raw and normalized zeros")
    require(abs(raw[0]-raw[1]) <= 2*error or
            (raw[0]-raw[1])*(norm[0]-norm[1]) > 0,
            "Raw and normalized loss orders disagree")
    bounds = [] if span is None else [(span, span)]
    for x, y in zip(raw, norm):
        if y:
            bounds.append((max(D(0), x-error)/y, (x+error)/y))
        else:
            require(x <= error, "Normalized zero inconsistent with raw loss")
    if bounds:
        low = max(a for a, _ in bounds)
        high = min(b for _, b in bounds)
        require(high > 0 and low-high <= D("1e-9")*low,
                "Cannot verify a common normalization scale", "insufficient")


def ranking(p, c, ids, expected_count, ev, source, opt, out):
    require(len(p) == len(c) == 1, "Ambiguous ranking keys" if p and c else "Missing ranking row",
            "incompatible" if p and c else "insufficient")
    p, c = p[0], c[0]
    counts = [natural(r["n_policies"], "n_policies", 2) for r in (p, c)]
    out["ranking_counts"] = counts
    require(counts[0] == counts[1], "Unequal ranking counts or pooled copies", "insufficient")
    n = counts[0]
    require(not expected_count or expected_count == n, "Ranking vs expected count", "insufficient")
    if p.get("n_train") and c.get("n_train"):
        require(p["n_train"] == c["n_train"], "Ranking sample size conflict")
    require(ev.get("passes") == [source] and ev.get("ids") and len(ids) == n
            and not out["unverified"] and not out.get("reference_conflict"),
            "Ranking needs attested retained IDs, one pass, common task and reference", "insufficient")
    ties = [natural(r["n_true_ties"], "n_true_ties") if r.get("n_true_ties") else None for r in (p, c)]
    require(all(t is None or t <= n*(n-1)//2 for t in ties), "Invalid tie count")
    if None not in ties:
        require(ties[0] == ties[1], "Ranking tie counts differ")
    losses = {}
    for col in ("regret", "regret_norm"):
        data = [r.get(col) for r in (p, c)]
        count = sum(v is not None and v.lower() not in ("", "nan") for v in data)
        require(count != 1, "Partial " + col + " pair", "insufficient")
        if count == 2:
            losses[col] = [decimal(v, col) for v in data]
            require(min(losses[col]) >= 0, "Negative " + col)
    require(losses, "No complete loss pair", "insufficient")
    normalized = "regret" not in losses
    name = "regret_norm" if normalized else "regret"
    span = decimal(ev["span"], "span") if "span" in ev else None
    if span is not None:
        require(span > 0, "Nonpositive reference span")
    vals = losses[name]
    if len(losses) == 2:
        check_scale(vals, losses["regret_norm"], span, opt.loss_error)
        support(losses["regret_norm"], n, D(0), True)
    elif not normalized and span is not None:
        support([v/span for v in vals], n, opt.loss_error/span, True)
    else:
        support(vals, n, opt.loss_error, normalized)
    require(opt.score_error == opt.gold_error == 0,
            "Use --loss-error for ranking rows", "insufficient")
    out["loss_column"] = name
    out.update(loss_only(*vals, opt.loss_error, ties == [0, 0], span, normalized))
    if out["switch"] == "yes" and "delta_low" in out:
        out["magnitude_vs_threshold"] = ("within" if max(abs(out["delta_low"]), abs(out["delta_high"]))
                                         <= opt.practical else "not_certified_within")
    out["notes"].append("Loss identity only. No leader set or tie-break recovery")

def inspect(key, rows, kind, stratum, expected, ev, opt):
    out = dict(dgp=key, found=bool(rows), notes=[], status="insufficient",
               switch="unknown", benefit="unknown", outcome="unresolved")
    try:
        require(rows, "Planned leaf absent", "insufficient")
        source = "boot" if opt.variant == "boot_total" else opt.variant
        attested = provenance(ev, opt.variant, out)
        ids, cfg, setup = metadata(opt.run, key, stratum[0], source, expected, ev, out)
        n = natural(cfg["n_policies"], "n_policies", 2) if "n_policies" in cfg else len(ids)
        raw = kind == "raw"
        p, c, pool, gold = select(rows, raw, source, opt.variant)
        if raw and "passes" in ev:
            require(source in ev["passes"], "Attested pass list excludes requested source")
            require({r["source"] for r in pool} == set(ev["passes"]),
                    "Observed plug-in passes differ from the declared list")
        common_fields(rows, cfg, out)
        if kind == "ranking":
            ranking(p, c, ids, n, ev, source, opt, out)
            out["status"] = "confirmed"
            return out
        require(not opt.loss_error, "Use --score-error and --gold-error for policy rows", "insufficient")
        gp, gc = grouped(p), grouped(c)
        # An observed superset can disprove completeness, never prove it.
        seen = {ident(r["policy_id"]) for r in rows}
        original = bool(ids)
        ids = ids or seen
        out.update(missing_plugin=sorted(ids-set(gp)), missing_target=sorted(ids-set(gc)),
                   extra_plugin=sorted(set(gp)-ids), extra_target=sorted(set(gc)-ids))
        pooled(pool, raw, ids, out, opt)
        require(p and c, "Missing plug-in or target pass", "insufficient")
        require(not (seen - ids), "Unexpected policy outside manifest")
        require(len(ids) >= 2, "Need at least two candidates", "insufficient")
        require(not n or len(ids) == n, "Observed count differs from plan", "insufficient")
        require(set(gp) == ids == set(gc), "Incomplete candidate set", "insufficient")
        if not original:
            out["notes"].append("Original IDs unknown. Assumes no candidate lost from every row")
        check_metadata(p+c, cfg, setup, out)
        x = scores(gp, not raw, out, "plug-in")
        y = scores(gc, False, out, "target")
        linked = raw
        if not raw:
            passes = ev.get("passes", [])
            out["notes"].append("Source column lost. Counts alone cannot prove pass coverage")
            out["anonymous_possible"] = possible({i:(min(v)-opt.score_error, max(v)+opt.score_error)
                                                  for i, v in x.items()})
            require(source in passes and all(len(v) == len(passes) for v in x.values()),
                    "Need attested complete passes, one copy per ID per pass", "insufficient")
            linked = len(passes) == 1
        g = references(p+c+gold, ids, out)
        if len(g) != len(ids):
            out["notes"].append("Choice from finite scores only. Upstream gold filter may differ")
        else:
            out["reference_span"] = max(g.values()) - sum(g.values())/len(ids)
        out.update(evaluate(x, y, g, opt, anonymous=not linked))
        out["verified_reference"] = bool(len(g) == len(ids) and "reference" not in out["unverified"])
        if out["switch"] == "yes" and not out["verified_reference"] and out.get("delta_low") is not None:
            out["notes"].append("Benefit assumes a common reference for all feasible choices")
        if (linked and out.get("pool_complete_ids") and out.get("pool_first")
                and out.get("target_first") and len(g) == len(ids)):
            out["pooled_display_switch"] = "yes" if out["pool_first"] != out["target_first"] else "no"
            if len(g) == len(ids) and all(
                    r.get("gold") and valid_gold(r, g) for r in pool):
                out["pooled_display_delta"] = g[out["target_first"]] - g[out["pool_first"]]
        out["status"] = "confirmed" if attested and original else "conditional"
        if stratum[-1] == "unknown":
            out["notes"].append("propensity_rows absent. Requires a common weighting regime")
    except Reject as exc:
        out.update(status=exc.status, reason=str(exc))
    except (KeyError, AttributeError, TypeError, json.JSONDecodeError, UnicodeError, OSError) as exc:
        out.update(status="insufficient", reason="Unreadable metadata: " + type(exc).__name__)
    return out


def valid_gold(row, ref):
    try:
        return decimal(row["gold"]) == ref[ident(row["policy_id"])]
    except (Reject, KeyError):
        return False
