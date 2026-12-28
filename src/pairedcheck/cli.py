"""One local export, one stratum, one contrast."""
import argparse
import csv
from decimal import localcontext, DecimalException
from pathlib import Path
import sys

from . import UPSTREAM, VERSION
from .audit import inspect
from .inputs import METHODS, decimal, evidence, plan, require, table
from .report import report, summarize, write_results


def parser():
    p = argparse.ArgumentParser(prog="paired-policy-check",
        description="Audit a single BayesianAFA multistep export locally.")
    p.add_argument("input", type=Path, help="Run folder or raw, policies or ranking CSV")
    p.add_argument("--out", type=Path, required=True, help="New output folder")
    p.add_argument("--run", type=Path, help="Matching run root if input is a CSV")
    p.add_argument("--evidence", type=Path, help="Optional per-leaf provenance declarations")
    p.add_argument("--variant", choices=METHODS, default="copula")
    for k in ("dataset", "propensity", "estimator", "propensity-rows"):
        p.add_argument("--"+k, help="Select a single observed stratum")
    p.add_argument("--ordered", action="store_true", help="Attest first-maximum CSV order")
    p.add_argument("--score-error", default="0", help="Absolute error per displayed mean")
    p.add_argument("--gold-error", default="0", help="Absolute error per common reference")
    p.add_argument("--loss-error", default="0", help="Absolute error per ranking loss, in input units")
    p.add_argument("--practical", default="0", help="Descriptive threshold in reference units")
    p.add_argument("--synthetic", action="store_true", help="Mark the report as synthetic")
    p.add_argument("--version", action="version", version=VERSION)
    return p


def analyze(opt):
    with localcontext() as ctx:
        ctx.prec = 520
        for k in ("score_error", "gold_error", "loss_error", "practical"):
            v = decimal(getattr(opt, k), k)
            require(v >= 0, "Error bounds and thresholds must be nonnegative")
            setattr(opt, k, v)
        path = opt.input
        if path.is_dir():
            require(not opt.run, "Use --run only with a CSV")
            opt.run = path
            path = path/"ipw_value"/"multistep_ipw_comparison.csv"
        if opt.run:
            require(opt.run.is_dir(), "Missing run directory")
        kind, stratum, data = table(path, opt)
        expected = plan(opt.run, stratum[0])
        if expected:
            require(set(data) <= set(expected), "Observed leaves outside supplied plan: " +
                    str(sorted(set(data)-set(expected))[:5]))
        ev = evidence(opt.evidence)
        keys = sorted(expected or data)
        require(set(ev) <= set(keys), "Unmatched evidence keys")
        rows = [inspect(k, data.get(k, []), kind, stratum, expected.get(k, {}),
                        ev.get(k, {}), opt) for k in keys]
        config = {k: v for k, v in vars(opt).items() if k not in ("input", "run", "evidence", "out")}
        config.update(evidence_supplied=bool(opt.evidence), run_supplied=bool(opt.run))
        config["synthetic"] |= "SYNTHETIC" in stratum[0].upper()
        return dict(version=VERSION, upstream=UPSTREAM, settings=config, format=kind,
                    stratum=stratum, leaves=rows, summary=summarize(rows, len(expected) or None))


def main(argv=None):
    opt = parser().parse_args(argv)
    try:
        doc = analyze(opt)
        write_results(opt.out, doc)
        print(report(doc), end="")
        return 0 if doc["summary"]["matched"] else 3
    except FileExistsError:
        print("Output already exists. Choose a new --out directory.", file=sys.stderr)
    except (OSError, ValueError, csv.Error, DecimalException, RecursionError) as exc:
        print(f"Cannot audit: {exc}", file=sys.stderr)
    return 2
