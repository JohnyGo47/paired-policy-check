"""SYNTHETIC aggregate tables. No model or patient records are used."""
import csv
from decimal import Decimal as D
from itertools import combinations
import json
from math import sqrt
from pathlib import Path

DATA = "SYNTHETIC"
COLUMNS = ("dgp dataset dgp_id policy_id features n_acquired initial action missing_rate "
           "n_train source propensity propensity_rows estimator group n_eval n_on_path "
           "n_mismatch n_steps n_rollouts propensity_value mean_ratio ess_weight n_draws "
           "mean std q2.5 q97.5 gold covers").split()
KEYS = "dataset dgp propensity estimator variant".split()
POL = KEYS + ("policy_id n_train n_eval n_on_path n_steps n_rollouts ess_weight mean gold "
              "bias abs_bias covers width").split()
RANK = KEYS + "n_train n_policies n_true_ties tau_b pair_acc regret regret_norm".split()
TABLE = "multistep_ipw_comparison"
P = [1, 0, 2, 0]
C = [0, 1, 3, 0]
G = ["-0.20", "-0.24", "-0.26", "-0.26", "-0.30"]


def key(j):
    return f"dgp{j:03d}_{DATA}/n500"


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2)+"\n", encoding="utf-8", newline="\n")


def csvfile(path, rows, columns=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, columns or list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def context(ids, passes=("copula",), variant="copula"):
    labels = {k: "SYNTHETIC-"+k for k in
              "run version split definitions initial reward costs weighting sample reference".split()}
    return dict(plugin=labels, target=labels.copy(), ids=list(ids), passes=list(passes), variant=variant)


def simple(a, b, gold, j=0, ids=None, source="copula"):
    ids = ids or list(range(len(a)))
    return [dict(dataset=DATA, dgp=key(j), policy_id=str(i), source=source,
                 group=group, propensity="path", propensity_rows="trajectory",
                 estimator="hajek", mean=str(v), gold=str(g))
            for group, values in (("plugin", a), ("posterior", b))
            for i, v, g in zip(ids, values, gold, strict=True)]


def policy_file():
    policies = []
    for i in range(5):
        stages = []
        for j in range(2):
            t = dict(feature="x", feature_index=0, op="gt", threshold=i*0.25+j,
                     scale=1, temperature=0.5)
            stages.append(dict(panel=f"panel{j}", cost=0, trigger=t))
        policies.append(dict(policy_id=i, policy_type="stochastic_escalation",
                             baseline_panels=["base"], max_panels=2, temperature=0.5,
                             base_rate=0.5, n_stages=2, stages=stages))
    setup = dict(policy_type="stochastic_escalation", initial_acquire_groups="base",
                 rollouts=4, n_features=3, n_steps=2, feature_names=["x", "y", "z"],
                 feature_groups={"base":[0], "panel0":[1], "panel1":[2]},
                 group_costs={"base":0, "panel0":0, "panel1":0}, policies=policies)
    return dict(setups={DATA:setup}, metadata=dict(description="SYNTHETIC ladders",
                                                  n_policies_per_setup=5, rollouts=4))


def full(j, source, group, winner, ref):
    for i in range(5):
        gold = group == "gold"
        draw = group == "posterior"
        value = D(ref[i]) if gold else D("-0.18") if i == winner else D("-0.22")-D(i)/100
        r = dict(dgp=key(j), dataset=DATA, dgp_id=f"dgp{j:03d}", policy_id=i, features="",
                 n_acquired=0, initial="base", action="", missing_rate="", n_train=5000 if gold else 250,
                 source=source, propensity="path", propensity_rows="trajectory", estimator="hajek",
                 group=group, n_eval=5000 if gold else 250, n_on_path=4100 if gold else 210,
                 n_mismatch=0, n_steps=1.3, n_rollouts=4.0, propensity_value=0.82, mean_ratio=1.0,
                 ess_weight=3900 if gold else 200, n_draws=200 if draw else 1,
                 mean=value, std="0.015" if draw else "nan", gold=ref[i])
        low, high = value-D(".03"), value+D(".03")
        r.update({"q2.5":low if draw else "nan", "q97.5":high if draw else "nan",
                  "covers":low <= D(ref[i]) <= high if draw else ""})
        yield r


def summaries(rows):
    # Elementary pair counting for the fixtures only. No import from the checker.
    pol, ranks, groups = [], [], {}
    for r in rows:
        if r["group"] == "gold":
            continue
        base = {k:r[k] for k in POL if k in r}
        base["variant"] = "plugin" if r["group"] == "plugin" else r["source"]
        bias = r["mean"] - D(r["gold"])
        base.update(bias=bias, abs_bias=abs(bias), width="" if r["group"]=="plugin" else "0.06",
                    covers="" if r["covers"] == "" else float(r["covers"]))
        pol.append(base)
        groups.setdefault((r["dgp"], base["variant"]), []).append(base)
    for block in groups.values():
        ties = pred = good = bad = 0
        for a, b in combinations(block, 2):
            x, y = a["mean"]-b["mean"], D(a["gold"])-D(b["gold"])
            ties += y == 0
            pred += x == 0
            good += x*y > 0
            bad += x*y < 0
        n = len(block)
        m = n*(n-1)//2
        values = [D(r["gold"]) for r in block]
        winner = max(block, key=lambda r:r["mean"])
        loss = max(values)-D(winner["gold"])
        span = max(values)-sum(values)/n
        row = {k:block[0][k] for k in KEYS}
        row.update(n_train=250, n_policies=n, n_true_ties=ties,
                   tau_b=(good-bad)/sqrt((m-pred)*(m-ties)),
                   pair_acc=0.5+0.5*(good-bad)/(m-ties), regret=loss, regret_norm=float(loss/span))
        ranks.append(row)
    return pol, ranks


def build(root):
    rows, plan, evidence = [], [], {}
    for j in range(5):
        did = f"dgp{j:03d}"
        filename = f"policies/{did}_{DATA}.json"
        plan.append(f"{did}\t{DATA}\t500\t0.05\t{42+j}\t{filename}\t5\t4\n")
        write(root/filename, policy_file())
        if j == 4:
            continue
        d = root/key(j)
        write(d/"policies.json", policy_file())
        write(d/"dgp_config.json", dict(dgp_id=did, dataset=DATA, experiment="multistep_policies",
              missingness="natural", n_train=500, n_trains="500", prevalence=.05,
              seed=42+j, n_policies=5, rollouts=4, panels="", max_panels="",
              posterior_variants="copula clt", boot=0, K=200, T=1000, score="neg_entropy",
              pool=10000, model="tabicl", n_estimators=4))
        evidence[key(j)] = context(range(5), ("copula","clt"))
        ref = G.copy()
        if j == 1:
            ref[1] = "-0.22"
        rows.extend(full(j, "gold", "gold", None, ref))
        for s in ("clt", "copula"):
            rc = dict(dataset_name=DATA, dataset=DATA, seed=42+j, max_train=500,
                      max_eval=100000, test_size=0.2, halved_pool_split=True,
                      nested_halved_split=True, max_pool=10000, target_prevalence=0.05,
                      natural_missingness=True, query_supported_only=True, model="tabicl",
                      emit_plugin_samples=True, policy_file=key(j)+"/policies.json", policy_setup=DATA)
            write(d/f"{DATA}_m{s}.runconfig.json", rc)
            win = 4 if s == "clt" and j == 3 else P[j]
            block = list(full(j, s, "plugin", win, ref))
            if win == 4:
                block[4]["mean"] = D("-0.17")
            for point, post in zip(block, full(j, s, "posterior", C[j], ref)):
                rows.extend([point, post])
    (root/"dgps.tsv").write_text("".join(plan), encoding="utf-8", newline="\n")
    write(root/"evidence.json", evidence)
    pol, rank = summaries(rows)
    for ext, data, cols in ((".csv", rows, COLUMNS), (".policies.csv", pol, POL), (".ranking.csv", rank, RANK)):
        csvfile(root/"ipw_value"/(TABLE+ext), data, cols)


if __name__ == "__main__":
    build(Path(__file__).resolve().parents[1]/"examples"/"SYNTHETIC")
