"""Independent checks on SYNTHETIC data only. Run via unittest discovery."""
import csv
from decimal import Decimal as D
from itertools import permutations, product
import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from fixtures import (DATA, TABLE, build, context, csvfile, key, simple, write)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
from pairedcheck.cli import analyze, parser
from pairedcheck.decision import possible
from pairedcheck.inputs import Reject


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def pair_accuracy(order):
    # True order is 0, 1, ..., n-1. Independent inversion calculation.
    return sum(i < j for p, i in enumerate(order) for j in order[p+1:]) / (len(order)*(len(order)-1)/2)


def scores(order):
    return [-order.index(i) for i in range(len(order))]


class Check(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.runroot = self.tmp/"SYNTHETIC"
        self.raw = self.runroot/"ipw_value"/(TABLE+".csv")
        self.ev = self.runroot/"evidence.json"

    def audit(self, rows=None, *options, ev=None, path=None):
        if rows is not None:
            path = self.tmp/"SYNTHETIC.csv"
            csvfile(path, rows)
        if ev is not None:
            write(self.tmp/"evidence.json", ev)
            options += ("--evidence", str(self.tmp/"evidence.json"))
        args = parser().parse_args([str(path or self.runroot), "--out", str(self.tmp/"out"), *options])
        return analyze(args)

    def one(self, rows, *args, **kwargs):
        return self.audit(rows, *args, **kwargs)["leaves"][0]

    def test_same_marginals(self):
        for alt, switches, up, down in (("AAABB",1,1,0), ("BBAAA",5,3,2)):
            rows = []
            for j, (p, c) in enumerate(zip("AABBB", alt)):
                rows += simple([int(p=="A"),int(p=="B")], [int(c=="A"),int(c=="B")],
                               [1,0], j, ids=["A","B"])
            doc = self.audit(rows)
            s = doc["summary"]
            self.assertEqual((s["switches"], s["better"], s["worse"]), (switches, up, down))
            for side, expected in (("plugin",[0,0,1,1,1]), ("target",[0,0,0,1,1])):
                observed = [r["recorded_"+side+"_regret"] for r in doc["leaves"]]
                self.assertEqual(sorted(observed), expected)
                self.assertEqual(sum(observed)/5, D("0.6" if side=="plugin" else "0.4"))

    def test_manual(self):
        build(self.runroot)
        doc = self.audit()
        s = doc["summary"]
        self.assertEqual((s["planned"], s["found"], s["matched"], s["conditional"]), (5,4,4,4))
        self.assertEqual(s["sum_exact_delta"], D(".02"))
        self.assertEqual((s["mean_gain"],s["mean_loss"]), (D(".04"),D(".02")))
        self.assertEqual(s["planned_bounds"], ["3/5","4/5"])
        self.assertEqual(s["planned_strict_bounds"], ["0/5","5/5"])
        self.assertEqual([r["outcome"] for r in doc["leaves"]],
                         ["better","worse","equal_switch","unchanged","unresolved"])
        self.assertEqual(doc["leaves"][3]["pooled_display_switch"],"yes")
        self.assertEqual(doc["leaves"][3]["pooled_display_delta"],D(".10"))
        self.assertEqual(doc["leaves"][3]["switch"],"no")
        s = self.audit(None,"--evidence",str(self.ev))["summary"]
        self.assertEqual(s["planned_strict_bounds"], ["3/5","4/5"])

    def test_upper_lower_pairs(self):
        for p, c, better in [([0,2,1], [0,1,2], False), ([1,0,2,3], [0,3,2,1], True)]:
            x = self.one(simple(scores(p),scores(c),scores(list(range(len(p))))))
            self.assertEqual(pair_accuracy(p) > pair_accuracy(c),better)
            self.assertEqual(x["outcome"],"better" if better else "unchanged")

    def test_offset_and_tail(self):
        a, b = [1,0], [0,1]
        doc = self.audit(simple(a,b,[0,3])+simple(b,a,[0,3],1))
        self.assertEqual((doc["summary"]["sum_exact_delta"],doc["summary"]["switches"]),(0,2))
        rare = sum((simple(a,b if j==0 else a,[0,100],j) for j in range(100)),[])
        many = sum((simple(a,b,[0,"0.0001"],j) for j in range(100)),[])
        s = self.audit(rare)["summary"]
        self.assertEqual((s["switches"],s["mean_exact_delta"]),(1,1))
        doc = self.audit(many,"--practical",".001")
        self.assertEqual(doc["summary"]["switches"],100)
        self.assertTrue(all(r["magnitude_vs_threshold"]=="within" for r in doc["leaves"]))

    def test_exhaustive_integer_oracle(self):
        # Direct independent choice with first-hit tie breaking, using every 3-vector.
        vectors = list(product(range(3),repeat=3))
        rows, want = [], []
        gold = [5, 5, -3]
        for j, (p, c) in enumerate(product(vectors,repeat=2)):
            rows += simple(p,c,gold,j)
            a,b = p.index(max(p)), c.index(max(c))
            want.append((str(a),str(b),gold[b]-gold[a]))
        doc = self.audit(rows,"--ordered")
        got = [(r["plugin_first"],r["target_first"],r["delta"]) for r in doc["leaves"]]
        self.assertEqual(got,want)
        s = doc["summary"]
        self.assertEqual(sum(r["recorded_plugin_regret"]-r["recorded_target_regret"]
                             for r in doc["leaves"]),s["sum_exact_delta"])
        self.assertEqual(s["mean_gain"]*s["gain_count"]-s["mean_loss"]*s["loss_count"],
                         s["sum_exact_delta"])

    def test_interval_oracle(self):
        intervals = [(i,j) for i in range(3) for j in range(i,3)]
        for boxes in product(intervals,repeat=3):
            for ordered in (True,False):
                expected = set()
                for point in product(*(range(i,j+1) for i,j in boxes)):
                    for i,v in enumerate(point):
                        if all(v>=w for w in point):
                            expected.add(i)
                            if ordered:
                                break
                self.assertEqual(possible(dict(enumerate(boxes)),ordered),sorted(expected))

    def test_invariants(self):
        a,b,g = [1,3,5], [4,2,3], [1,2,3]
        rows = simple(a,b,g) + simple(b,a,g,1)
        before = self.audit(rows)
        random.Random(11).shuffle(rows)
        self.assertEqual(self.audit(rows),before)
        rekeyed = simple([x+10 for x in a], [x+10 for x in b],g,ids=["c","b","a"])
        self.assertEqual(self.one(rekeyed)["delta"],-2)
        self.assertEqual(self.one(rekeyed)["plugin_gap"],2)
        self.assertEqual(self.audit(list(reversed(rows)))["summary"],before["summary"])

    def test_top_ties(self):
        r = simple([1,1,0],[1,1,0],[0,1,0])
        r[3],r[4] = r[4],r[3]
        x = self.one(r)
        self.assertEqual((x["switch"],x["top_set_change"]),("unknown","no"))
        y = self.one(r,"--ordered")
        self.assertEqual((y["tie_mode"],y["switch"],y["delta"]),("order_only","yes",1))
        self.assertEqual(self.one(r[::-1],"--ordered")["delta"],-1)
        z = self.one(simple([2,1,1],[2,0,1],[3,2,1]))
        self.assertEqual(z["tie_mode"],"unique")
        self.assertEqual(z["switch"],"no")
        x = self.one(simple([3,3,0],[0,1,2],[1,2,4]))
        self.assertEqual((x["switch"],x["benefit"],x["delta_low"],x["delta_high"]),("yes","better",2,3))

    def test_rounding(self):
        r = simple(["1.01",1],[0,1],[1,"1.01"])
        self.assertEqual(self.one(r,"--score-error",".005")["switch"],"unknown")
        self.assertEqual(self.one(r,"--score-error",".004")["switch"],"yes")
        x = self.one(r,"--gold-error",".005")
        self.assertEqual((x["benefit"],x["switch"]),("unknown","yes"))
        self.assertEqual(self.one(r,"--gold-error",".004")["benefit"],"better")
        self.assertEqual(self.one(simple([1,2],[2,1],[1,1]))["outcome"],"equal_switch")

    def test_shared_error_same_action(self):
        r = simple([2,1],[3,0],[1,2])
        self.assertEqual(self.one(r,"--gold-error","50")["delta"],0)

    def test_pass_pooling(self):
        first = simple([3,2],[1,2],[1,2])
        for values, mode in (([3,2],"identical"),([5,4],"same_top"),([1,6],"different_top")):
            r = first+simple(values,[2,1],[1,2],source="clt")
            x = self.one(r)
            self.assertEqual(x["across_passes"],mode)
            self.assertEqual(x["switch"],"yes")
            if mode == "same_top":
                self.assertEqual(x["unlinked_possible"],["0","1"])
            if mode == "different_top":
                self.assertEqual(x["pooled_display_switch"],"no")
            self.assertEqual(self.one(r[:-3])["incomplete_passes"]["clt"]["missing"],["1"])
            self.assertTrue(self.one(r[:-3])["pool_uneven"])

    def test_missing_and_changed(self):
        r = simple([3,2,1],[1,2,3],[0,1,2])
        for pos in range(6):
            self.assertEqual(self.one(r[:pos]+r[pos+1:])["status"],"insufficient")
        r[-1]["policy_id"]="4"
        self.assertEqual(self.one(r)["status"],"insufficient")
        r = simple([1,2],[2,1],[0,1])
        self.assertEqual(self.one(r,ev={key(0):context([0,1,2])})["status"],"insufficient")
        self.assertEqual(self.one(r+[r[0].copy()])["outcome"],"worse")
        self.assertEqual(self.one(r+[dict(r[0],mean="9")])["status"],"incompatible")

    def test_bad_gold_preserves_id(self):
        r = simple([1,2],[2,1],[0,1])
        for value in ("4","nan","","inf"):
            r[0]["gold"]=value
            x = self.one(r)
            self.assertEqual((x["switch"],x["benefit"]),("yes","unknown"))
            self.assertNotIn("delta",x)
        for row in r:
            del row["gold"]
        self.assertEqual(self.one(r)["switch"],"yes")

    def test_variant_semantics(self):
        for method in ("boot","marginal","clt","copula","boot_total"):
            r = simple([1,2],[2,1],[0,1],source="boot" if method=="boot_total" else method)
            if method == "boot_total":
                r += [dict(x,source="boot_total",group="boot_total",mean="0" if i==0 else "3")
                      for i,x in enumerate(r[2:])]
            x = self.one(r,"--variant",method)
            self.assertEqual(x["switch"],"no" if method=="boot_total" else "yes")

    def test_context(self):
        r = simple([3,1],[1,3],[2,1])
        for k in context([0,1])["target"]:
            e = context([0,1])
            e["target"][k] += "_different"
            x = self.one(r,ev={key(0):e})
            if k == "reference":
                self.assertEqual((x["switch"],x["benefit"]),("yes","unknown"))
            else:
                self.assertEqual(x["status"],"incompatible")
        x = self.one(r,ev={key(0):{"ids":[0,1],"variant":"copula"}})
        self.assertEqual(x["status"],"conditional")

    def test_corrupt_inputs(self):
        path = self.tmp/"SYNTHETIC.csv"
        for t in ("", "dataset,dgp,dgp\n", "bad,fields\nx,y\n",
                  "dataset,dgp,propensity,estimator,source,group,policy_id,mean\nx,y,z\n"):
            path.write_text(t,encoding="utf-8")
            with self.assertRaises(Reject):
                self.audit(path=path)
        r = simple([1,2],[2,1],[1,0])
        for v in ("", "NaN", "-inf", "1e90000", "3k", "1_2"):
            r[2]["mean"]=v
            self.assertEqual(self.one(r)["status"],"insufficient")
        r[2]["mean"]="1"
        for col in ("mean","source","estimator","policy_id"):
            with self.assertRaises(Reject):
                self.audit([{k:v for k,v in row.items() if k!=col} for row in r])
        with self.assertRaises(Reject):
            self.audit(r,"--gold-error","-1")
        self.assertEqual(self.one([dict(x,n_eval="1.5") for x in r])["status"],"insufficient")
        self.assertEqual(self.one([dict(x,n_draws="0") for x in r])["status"],"insufficient")

    def test_no_implicit_join(self):
        r = simple([1,2],[2,1],[1,0])
        for col in ("dataset","propensity","estimator","propensity_rows"):
            second = [dict(x,**{col:"design"}) for x in r]
            with self.assertRaises(Reject):
                self.audit(r+second)
            self.assertEqual(self.one(r+second,"--"+col.replace("_","-"),r[0][col])["switch"],"yes")
        for row in r[2:]:
            row["dgp"]=key(2)
        s = self.audit(r)["summary"]
        self.assertEqual((s["matched"],s["excluded"],s["matched_bounds"]),(0,2,None))

    def test_manifest_conflicts(self):
        build(self.runroot)
        d = self.runroot/key(0)
        path = d/"policies.json"
        setup = json.loads(path.read_text())
        setup["setups"][DATA]["policies"][0]["stages"][0]["cost"]=3
        write(path,setup)
        self.assertEqual(self.audit()["leaves"][0]["status"],"incompatible")
        build(self.runroot)
        f = d/"SYNTHETIC_mcopula.runconfig.json"
        write(f,{"seed":999})
        self.assertEqual(self.audit()["leaves"][0]["status"],"incompatible")
        f.write_text('{"seed":42,"seed":42}',encoding="utf-8")
        self.assertEqual(self.audit()["leaves"][0]["status"],"incompatible")
        f.write_text("{",encoding="utf-8")
        self.assertEqual(self.audit()["leaves"][0]["status"],"insufficient")
        (self.runroot/"dgps.tsv").write_text("x\tbad\n",encoding="utf-8")
        with self.assertRaises(Reject):
            self.audit()

    def test_anonymous(self):
        path = self.tmp/"anon.policies.csv"
        build(self.runroot)
        f = self.raw.with_suffix(".policies.csv")
        self.assertEqual(self.audit(path=f)["summary"]["matched"],0)
        doc = self.audit(None,"--run",str(self.runroot),"--evidence",str(self.ev),path=f)
        self.assertEqual(doc["summary"]["planned_bounds"],["3/5","5/5"])
        self.assertEqual(doc["leaves"][3]["switch"],"unknown")
        rows = read(f)
        csvfile(path,rows[1:])
        x = self.audit(None,"--evidence",str(self.ev),path=path)["leaves"][0]
        self.assertEqual(x["status"],"insufficient")
        # Neither pass is identified, yet the target beats both possible winners.
        r = [dict(dataset=DATA, dgp=key(0), propensity="path",estimator="hajek",
                  variant=v, policy_id=i, mean=x, gold=i)
             for v,z in (("plugin",[4,1,0]),("plugin",[1,4,0]),("copula",[0,1,5]))
             for i,x in enumerate(z)]
        e = {key(0):context([0,1,2],["clt","copula"])}
        x = self.one(r,ev=e)
        self.assertEqual((x["plugin_possible"],x["switch"],x["benefit"]),(["0","1"],"yes","better"))
        self.assertEqual((x["delta_low"],x["delta_high"]),(1,2))
        r[3]["mean"]=9
        r[4]["mean"]=2
        self.assertEqual(self.one(r,ev=e)["plugin_possible"],["0"])

    def test_ranking(self):
        build(self.runroot)
        f = self.raw.with_suffix(".ranking.csv")
        self.assertEqual(self.audit(None,"--evidence",str(self.ev),path=f)["summary"]["matched"],0)
        r = [dict(dataset=DATA,dgp=key(0),propensity="path",estimator="hajek",variant=v,
                  n_policies=3,n_true_ties=0,regret=z) for v,z in (("plugin",1),("copula",0))]
        ev = {key(0):context([0,1,2])}
        self.assertEqual(self.one(r)["status"],"insufficient")
        self.assertEqual(self.one(r,ev=ev)["benefit"],"better")
        self.assertEqual(self.one(r,"--loss-error",".5",ev=ev)["switch"],"unknown")
        r[1]["regret"]=1
        self.assertEqual(self.one(r,ev=ev)["switch"],"no")
        for row in r:
            row["n_true_ties"]=1
        self.assertEqual(self.one(r,ev=ev)["switch"],"unknown")
        for row in r:
            row["regret_norm"]=row.pop("regret")
        # The third (best) policy has zero regret. The other two must sum to 3.
        r[0]["regret_norm"]="1.75"
        r[1]["regret_norm"]="1.25"
        x = self.one(r,ev=ev)
        self.assertEqual(x["benefit"],"better")
        self.assertNotIn("delta",x)
        ev[key(0)]["span"]="0.2"
        self.assertEqual(self.one(r,ev=ev)["delta"],D(".1"))
        ev[key(0)]["span"]="0"
        self.assertEqual(self.one(r,ev=ev)["status"],"incompatible")
        r[1]["regret_norm"]="nan"
        ev[key(0)].pop("span")
        self.assertEqual(self.one(r,ev=ev)["status"],"insufficient")

    def test_cli_readonly(self):
        build(self.runroot)
        original = {p:p.read_bytes() for p in self.runroot.rglob("*") if p.is_file()}
        cmd = [sys.executable,str(ROOT/"src"),str(self.runroot),"--out","audit"]
        def run():
            return subprocess.run(cmd, cwd=self.tmp, capture_output=True, text=True)
        result = run()
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn("3/4",result.stdout)
        self.assertEqual(run().returncode,2)
        self.assertEqual(original,{p:p.read_bytes() for p in self.runroot.rglob("*") if p.is_file()})
        cmd[2]=str(self.raw.with_suffix(".ranking.csv"))
        cmd[-1]="another"
        self.assertEqual(run().returncode,3)
        cmd[2]="missing.csv"
        self.assertEqual(run().returncode,2)


if __name__ == "__main__":
    unittest.main()
