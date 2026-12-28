"""Read only explicit aggregate data and known plan/config files."""
import csv
import json
import re
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path

METHODS = ("copula", "clt", "marginal", "boot", "boot_total")
CONTEXT = ("run", "version", "split", "definitions", "initial", "reward", "costs",
           "weighting", "sample", "reference")
KEYS = ("dataset", "dgp", "propensity", "estimator")


class Reject(ValueError):
    def __init__(self, reason, status="insufficient"):
        self.status = status
        super().__init__(reason)


def require(condition, reason, status="incompatible"):
    if not condition:
        raise Reject(reason, status)


def decimal(x, label="number"):
    if isinstance(x, bool) or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", str(x)):
        raise Reject("Invalid or non-finite " + label)
    value = D(str(x))
    if not value.is_finite() or abs(value.adjusted()) > 100 or len(value.as_tuple().digits) > 35:
        raise Reject("Outside supported decimal range for " + label)
    return value


def natural(x, label, minimum=0):
    v = decimal(x, label)
    if v != int(v) or v < minimum or v > 10**12:
        raise Reject("Invalid count for " + label)
    return int(v)


def ident(x):
    # Preserve textual labels and reject ambiguous whitespace.
    if isinstance(x, bool) or not isinstance(x, (str, int)):
        raise Reject("Invalid ID type")
    v = str(x)
    if not v or v.strip() != v or any(ord(c) < 32 for c in v):
        raise Reject("Blank or ambiguous ID")
    return v


def leaf(x):
    v = ident(x).replace("\\", "/")
    if any(p in ("", ".", "..") or ":" in p for p in v.split("/")):
        raise Reject("Invalid relative dgp key")
    return v


def unique_object(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise Reject("Duplicate JSON key", "incompatible")
    return d


def read_json(path):
    def bad(_):
        raise Reject("Non-finite JSON constant")
    obj = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object,
                     parse_constant=bad, parse_float=D)
    require(isinstance(obj, dict), "Expected a JSON object", "insufficient")
    return obj


def safe(root, *parts):
    path = root.joinpath(*parts).resolve()
    require(path.is_relative_to(root.resolve()), "Metadata outside run directory")
    return path


def table(path, opts):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        header = reader.fieldnames or []
        cols = set(header)
        require(header and len(cols) == len(header) and all(k and k.strip() == k for k in header),
                "Empty or ambiguous CSV header")
        raw = bool({"source", "group"} & cols)
        require(not (raw and "variant" in cols), "Ambiguous table type")
        rank = not raw and "policy_id" not in cols
        need = set(KEYS) | ({"source", "group"} if raw else {"variant"})
        need |= {"n_policies"} if rank else {"policy_id", "mean"}
        require(need <= cols, "Missing columns: " + ", ".join(sorted(need-cols)), "insufficient")
        if rank:
            require("regret" in cols or "regret_norm" in cols, "Missing loss column", "insufficient")
        data = defaultdict(list)
        strata = set()
        for r in reader:
            if None in r or None in r.values():
                raise Reject(f"Ragged CSV at line {reader.line_num}")
            key = tuple(ident(r[k]) for k in ("dataset", "propensity", "estimator"))
            if any(v is not None and v != k for v, k in zip(
                    (opts.dataset, opts.propensity, opts.estimator), key)):
                continue
            if "propensity_rows" in cols:
                regime = ident(r["propensity_rows"])
                require(regime in ("design", "trajectory"), "Unknown propensity_rows")
                if opts.propensity_rows and opts.propensity_rows != regime:
                    continue
            else:
                require(not opts.propensity_rows, "Cannot filter missing propensity_rows", "insufficient")
                regime = "unknown"
            strata.add((*key, regime))
            data[leaf(r["dgp"])].append(r)
        require(data, "No rows match the selection", "insufficient")
        if len(strata) != 1:
            raise Reject("Select one stratum with --dataset, --propensity, --estimator and/or "
                         "--propensity-rows. Found: " + str(sorted(strata)[:8]))
        return ("raw" if raw else "ranking" if rank else "policies"), strata.pop(), data


def plan(root, dataset):
    if not root:
        return {}
    path = safe(root, "dgps.tsv")
    if not path.is_file():
        return {}
    expected = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.reader(f, delimiter="\t", strict=True):
            if not row:
                continue
            require(len(row) == 8, "Invalid headerless dgps.tsv row")
            did, ds, sizes, prev, seed, filename, count, roll = row
            if ds != dataset:
                continue
            for size in sizes.split(","):
                name = leaf(f"{ident(did)}_{ds}/n{natural(size, 'size', 2)}")
                require(name not in expected, "Duplicate planned leaf")
                expected[name] = dict(dataset=ds, dgp_id=did, n_train=int(size),
                                      seed=natural(seed, "seed"), prevalence=decimal(prev),
                                      n_policies=natural(count, "n_policies", 2),
                                      rollouts=natural(roll, "rollouts", 1))
    require(expected, "Dataset missing from supplied plan")
    return expected


def evidence(path):
    if not path:
        return {}
    out = {}
    for key, obj in read_json(path).items():
        k = leaf(key)
        require(k not in out and isinstance(obj, dict), "Duplicate or invalid evidence leaf")
        require(set(obj) <= {"plugin", "target", "ids", "passes", "span", "variant"}, "Unknown evidence field")
        for which in ("plugin", "target"):
            side = obj.get(which, {})
            require(isinstance(side, dict) and set(side) <= set(CONTEXT), "Invalid evidence context")
            for token in side.values():
                require(isinstance(token, str) and ident(token), "Use nonempty provenance strings")
        for name in ("ids", "passes"):
            if name in obj:
                v = obj[name]
                require(isinstance(v, list) and v, "Empty evidence list")
                obj[name] = [ident(i) for i in v]
                require(len(v) == len(set(obj[name])), "Repeated evidence entry")
        if "passes" in obj:
            require(set(obj["passes"]) <= set(METHODS[:-1]), "Unknown pass")
        out[k] = obj
    return out


def setup_ids(setup):
    policies = setup.get("policies")
    require(isinstance(policies, list) and len(policies) >= 2 and
            all(isinstance(p, dict) and "policy_id" in p for p in policies),
            "Malformed policy manifest", "insufficient")
    ids = [ident(p["policy_id"]) for p in policies]
    require(len(set(ids)) == len(ids), "Duplicate manifest ID")
    return set(ids)


def metadata(root, key, dataset, source, expected, ev, out):
    """Compare available evidence. Never dereference embedded policy_file paths."""
    warnings = out["notes"]
    ids = set(ev.get("ids", []))
    cfg = {}
    setup = {}
    if root:
        directory = safe(root, key)
        f = safe(directory, "dgp_config.json")
        if f.is_file():
            cfg = read_json(f)
            require(cfg.get("dataset", dataset) == dataset, "Dataset vs config")
            for name, value in expected.items():
                if name in cfg:
                    require(cfg[name] == value, "Plan vs config: " + name)
            if "experiment" in cfg:
                require(cfg["experiment"] == "multistep_policies", "Wrong experiment")
        else:
            warnings.append("No leaf config")
        did = cfg.get("dgp_id", expected.get("dgp_id"))
        candidates = [safe(directory, "policies.json")]
        if did is not None:
            candidates.append(safe(root, "policies", f"{did}_{dataset}.json"))
        for fp in candidates:
            if fp.is_file():
                obj = read_json(fp)
                item = obj.get("setups", {}).get(dataset)
                require(isinstance(item, dict), "Policy setup missing dataset")
                found = setup_ids(item)
                if ids:
                    require(ids == found, "Inconsistent policy lists")
                if setup:
                    # Feature-group insertion order is meaningful in this format.
                    require(setup == item and list(setup.get("feature_groups", {})) ==
                            list(item.get("feature_groups", {})), "Policy definition/order conflict")
                setup, ids = item, found
        config_file = safe(directory, f"{dataset}_m{source}.runconfig.json")
        if config_file.is_file():
            rc = read_json(config_file)
            base = {**expected, **cfg, "dataset": dataset}
            for a, b in (("dataset", "dataset"), ("policy_setup", "dataset"),
                         ("seed", "seed"), ("max_train", "n_train"),
                         ("max_pool", "pool"), ("model", "model"),
                         ("target_prevalence", "prevalence")):
                if a in rc and b in base and rc[a] is not None:
                    require(rc[a] == base[b], "Split/config conflict: " + a)
            if rc.get("emit_plugin_samples") is False:
                raise Reject("Run config disables plug-in", "incompatible")
        else:
            warnings.append("No pass runconfig")
    merged = {**expected, **cfg}
    if ids and "n_policies" in merged:
        require(len(ids) == natural(merged["n_policies"], "n_policies", 2), "Policy count vs plan")
    if "rollouts" in setup and "rollouts" in merged:
        require(setup["rollouts"] == merged["rollouts"], "Rollout config conflict")
    out["planned_size"] = merged.get("n_train")
    out["score"] = merged.get("score")
    out["expected_ids"] = sorted(ids)
    return ids, merged, setup


def provenance(ev, variant, out):
    if ev:
        require(ev.get("variant") == variant, "Evidence is for another variant or lacks variant")
    missing = []
    for key in CONTEXT:
        x, y = (ev.get(side, {}).get(key) for side in ("plugin", "target"))
        if x is None or y is None:
            missing.append(key)
        elif key == "reference":
            if x != y:
                out["notes"].append("Reference identity conflict")
                out["reference_conflict"] = True
        else:
            require(x == y, "Provenance conflict: " + key)
    out["unverified"] = missing
    return not (set(missing) - {"reference"})
