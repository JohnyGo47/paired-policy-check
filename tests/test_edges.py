"""SYNTHETIC regression and partial-identification checks."""
import itertools
from decimal import Decimal as D
import unittest

import test_check as base
from fixtures import build, context, key, simple


class Edges(unittest.TestCase):
    setUp = base.Check.setUp
    one = base.Check.one
    audit = base.Check.audit

    def test_provenance_in_extended_csv(self):
        r = simple([2,1],[1,2],[0,1])
        for name in ("run_id","split_id","score","policy_hash","costs"):
            x = self.one([dict(row,**{name:"X" if j<2 else "Y"}) for j,row in enumerate(r)])
            self.assertEqual(x["status"],"incompatible")
        self.assertEqual(self.one(r,ev={key(0):context([0,1],["clt"])})["status"],"incompatible")
        x = self.one([dict(row,reference_id=str(i//2)) for i,row in enumerate(r)])
        self.assertEqual((x["switch"],x["benefit"]),("yes","unknown"))

    def test_nonpositive_support(self):
        r = simple([2,1],[1,2],[0,1])
        for field in ("n_on_path","ess_weight","n_eval"):
            x = self.one([dict(row, **{field:"0"}) for row in r])
            self.assertEqual(x["status"],"insufficient")

    def test_missing_gold_loser(self):
        x = self.one(simple([2,1,0],[1,2,0],[0,1,"nan"]))
        self.assertEqual(x["benefit"],"better")
        self.assertEqual(x["missing_gold_ids"],["2"])
        self.assertNotIn("recorded_plugin_regret",x)

    def test_conflicting_normalizations(self):
        r = [dict(dataset="SYNTHETIC",dgp=key(0),propensity="path",estimator="hajek",variant=v,
                  n_policies=3,n_true_ties=0,regret=z,regret_norm="0")
             for v,z in (("plugin","1"),("copula","0"))]
        ev = {key(0):context([0,1,2])}
        self.assertEqual(self.one(r,ev=ev)["status"],"incompatible")
        r[0]["regret_norm"]="2"
        self.assertEqual(self.one(r,ev=ev)["benefit"],"better")
        r[1].update(regret="0.4",regret_norm="0.4")
        self.assertEqual(self.one(r,ev=ev)["status"],"insufficient")

    def test_both_loss_oracles(self):
        # Independent enumeration with nonconstant reference values across leaves.
        for i, j in itertools.product(range(4),repeat=2):
            g = [4,0,1,3]
            span = 2
            rows = [dict(dataset="SYNTHETIC",dgp=key(0),propensity="path",estimator="hajek",
                         variant=v,n_policies=4,n_true_ties=0,regret_norm=str((4-g[a])/span))
                    for v,a in (("plugin",i),("copula",j))]
            x = self.one(rows,ev={key(0):dict(context(range(4)),span=span)})
            self.assertEqual((x["switch"],x["delta"]),("yes" if i!=j else "no",g[j]-g[i]))

    def test_pool_order_and_multiplicity(self):
        r = simple([3,2],[1,3],[0,1])
        second = simple([1,3],[1,3],[0,1],source="clt")
        a = self.one(r+second,"--ordered")
        b = self.one(second+r,"--ordered")
        self.assertEqual((a["pool_first"],b["pool_first"]),("0","1"))
        self.assertEqual((a["switch"],b["switch"]),("yes","yes"))
        duplicate = self.one(r+[r[0]])
        self.assertEqual(duplicate["reference_span"],D("0.5"))
        self.assertTrue(duplicate["pool_span"] > D("0.66"))
        self.assertEqual(duplicate["switch"],"yes")

    def test_incomplete_foreign_pass(self):
        r = simple([3,1],[3,1],[1,0])
        # Absent policy 1 may or may not be the other pass's winner.
        r += simple([2,1],[1,2],[1,0],source="clt")[:1]
        x = self.one(r)
        self.assertEqual(x["outcome"],"unchanged")
        self.assertEqual(x["incomplete_passes"]["clt"]["missing"],["1"])

    def test_evidence_without_metadata(self):
        r = simple([2,1],[1,2],[0,1])
        e = context([0,1])
        del e["plugin"]["split"]
        x = self.one(r,ev={key(0):e})
        self.assertEqual(x["status"],"conditional")
        self.assertIn("split",x["unverified"])

    def test_gap_not_gold(self):
        x = self.one(simple(["0.3","0.301"],["0.4","0.3"],[0,100]))
        self.assertEqual(x["plugin_gap"],D("0.001"))
        self.assertEqual(x["delta"],-100)

    def test_oracle_interval_with_anonymous_passes(self):
        # Enumerate every reassignment of two copies within each ID.
        for vals in (((5,1),(4,2),(0,0)), ((5,6),(4,3),(0,0)),
                     ((1,1),(1,1),(0,0)), ((3,2),(0,0),(3,4))):
            rows = [dict(dataset="SYNTHETIC", dgp=key(0), propensity="path", estimator="hajek",
                         variant="plugin", policy_id=i, mean=v, gold=i)
                    for i,pair in enumerate(vals) for v in pair]
            rows += [dict(rows[0],variant="copula",policy_id=i,mean=v,gold=i)
                     for i,v in enumerate([0,1,2])]
            e = {key(0):context(range(3),["clt","copula"])}
            x = self.one(rows,ev=e)
            wins = {i for scores in itertools.product(*vals) for i in range(3)
                    if scores[i]==max(scores)}
            self.assertEqual(x["plugin_possible"],sorted(map(str,wins)))
            self.assertEqual((x["delta_low"],x["delta_high"]),(2-max(wins),2-min(wins)))
