# Paired Policy Check

**When a correction changes the ranking, does it change the selected policy for the better?** Compare Copula with the plug-in estimate from the same pass, using saved multistep BayesianAFA results.

Run from the repository root with Python 3.10 or newer. No third-party packages or network access are needed.

```sh
python src examples/SYNTHETIC --out audit
```

### Synthetic example

```text
Planned 5 | found 4 | matched 4 | excluded 1
Matched by supplied provenance 0 | conditional 4
Definite switches 3/4 | same 1 | unknown choice 0
Better 1 | worse 1 | equal-value switch 1 | unresolved 0
```

The gain of 0.04 and the loss of 0.02 leave a net gain of 0.02 across the four observed tasks. One planned task is missing. Assuming comparable pairs, the switch rate over the plan is between 3/5 and 4/5. Without that assumption the bounds are 0/5 to 5/5. The CSV alone cannot prove that the splits match.

**Why preserve the source?** On the fourth synthetic task (`dgp003_SYNTHETIC/n500`), pooling plug-in estimates from different passes changes the baseline.

| Baseline | Plug-in ID | Copula ID | Reference gain |
|---|---:|---:|---:|
| Same pass | 0 | 0 | 0.00 |
| Pooled passes | 4 | 0 | +0.10 |

The extra apparent gain is a property of this constructed example. No Sepsis results were used. This example makes no claim about the published analysis or Figure D.12.

[Example report](examples/expected_outputs/report.txt) · [Per-task CSV](examples/expected_outputs/leaves.csv) · [Full audit](examples/expected_outputs/audit.json) · [Input formats](docs/formats.md) · [Decision rules](docs/method.md)

## Is this useful for your archive?

If you already have verified pairs of selected IDs and reference values, compare them directly. Use this checker to reconstruct pairs, flag missing candidates and conflicting metadata, and see whether ties or missing source labels affect your conclusion. Keep the original and any selected subset of policies in separate runs. All processing stays local.

## Use your own aggregate export

Keep one run per input. Replace the paths and filters with values in your run. The folder form looks for `ipw_value/multistep_ipw_comparison.csv` and reads available plan and configuration files. Specify one dataset, propensity, estimator and row regime when several are present.

```sh
python src path/to/run --dataset physionet2019 --propensity path --estimator hajek --propensity-rows trajectory --out audit-path
```

A standalone CSV also works. Omit unused filters for a single stratum. Start with the original comparison CSV if available. The policy and ranking summaries lose information and may require [explicit evidence](docs/formats.md#optional-evidence). A ranking-only input can be insufficient even when both rows exist.

```sh
python src path/to/multistep_ipw_comparison.csv --propensity path --out audit-local
python src examples/SYNTHETIC --evidence examples/SYNTHETIC/evidence.json --out audit-attested
python src examples/SYNTHETIC --score-error 0.001 --gold-error 0.002 --practical 0.01 --out audit-bounds
python src --help
```

Use a new output directory for each call. The tool leaves inputs unchanged.

| Output | What to check |
|---|---|
| `report.txt` | Denominators, exclusions, switch bounds, sizes of gains and losses, pooled sensitivity |
| `leaves.csv` | Full leaf key, decision, gaps, possible winners, notes and reasons for exclusions |
| `audit.json` | Settings, comparison status, missing evidence and structured diagnostics. Decimal measurements use strings to preserve precision |

Exit 0 means at least one matched pair, including conditional ones. Exit 3 writes a report with no usable pairs. Exit 2 indicates a command, file or schema error. Inspect the report before using any count.

## Interpretation

A match is conditional unless provenance and the original candidates are supplied and consistent. An estimate can change the winning ID without changing its reference value. An unknown tie order can leave the choice unresolved. The reference is itself an estimate. Scores and weights can both change. Counts describe the selected tasks and carry no clinical, causal or significance claim.

## Portable installation and tests

Python's standard library can bundle the application into one portable file. Copy that file to a local machine with Python. No package manager is needed.

```sh
python -m zipapp src -o paired-policy-check.pyz
python paired-policy-check.pyz examples/SYNTHETIC --out audit-portable
python -m unittest discover -s tests -v
python tests/independent.py .
```

To rebuild only the included synthetic input fixtures in a working copy, run `python tests/fixtures.py`. This writes to `examples/SYNTHETIC`. The tests use temporary directories and a separate reference calculation. The [verification guide](docs/verification.md) suggests independent challenges.

## Scope and license

Independent project, version 0.1.1. The input schema was checked against [BayesianAFA at c31b05d](https://github.com/reAIM-Lab/BayesianAFA/tree/c31b05d3c7dca3c886ea1e547524bf99e860ef05) accompanying [Evaluation of Active Feature Acquisition Policies with Tabular Foundation Models](https://arxiv.org/abs/2610.07406) by Kobayashi, Madaan and Joshi. See the [value export](https://github.com/reAIM-Lab/BayesianAFA/blob/c31b05d3c7dca3c886ea1e547524bf99e860ef05/src/value/multistep_ipw.py#L787-L849) and [summary construction](https://github.com/reAIM-Lab/BayesianAFA/blob/c31b05d3c7dca3c886ea1e547524bf99e860ef05/src/value/summarize_multistep.py#L81-L125).

Verification used source inspection and synthetic fixtures on CPython 3.14.4. The exact configuration behind the published figures is unverified. The checker does not estimate clinical outcomes, predict when to apply a correction or reconstruct a switch rate from unpaired averages. No affiliation with or endorsement by the authors or their institution is implied.

[BSD-3-Clause](LICENSE) covers the code, documentation and synthetic examples in this repository. The article, upstream software and external data retain their own terms.
