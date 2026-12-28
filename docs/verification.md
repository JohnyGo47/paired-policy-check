# Independent verification

Run all commands from the extracted repository root. Choose a new destination on each invocation.

```sh
python -m unittest discover -s tests -v
python tests/independent.py .
python src examples/SYNTHETIC --out audit-check
python src examples/SYNTHETIC/ipw_value/multistep_ipw_comparison.policies.csv --run examples/SYNTHETIC --evidence examples/SYNTHETIC/evidence.json --out audit-policies
python src examples/SYNTHETIC/ipw_value/multistep_ipw_comparison.ranking.csv --run examples/SYNTHETIC --out audit-ranking
```

The first audit should reproduce all three files in examples/expected_outputs. In the policy summary the fourth observed leaf has ambiguous source attribution, giving planned bounds of 3/5 to 5/5. The ranking example should exit 3. Its ten plug-in rows and five target rows cannot certify matched candidates.

## Manual challenges

Use a new local file called `SYNTHETIC.csv` with this minimal header and four rows. Invoke `python src SYNTHETIC.csv --out audit-mini`.

```csv
dataset,dgp,policy_id,source,group,propensity,propensity_rows,estimator,mean,gold
SYNTHETIC,dgpA/n500,A,copula,plugin,path,trajectory,hajek,-0.30,-0.20
SYNTHETIC,dgpA/n500,B,copula,plugin,path,trajectory,hajek,-0.29,-0.25
SYNTHETIC,dgpA/n500,A,copula,posterior,path,trajectory,hajek,-0.28,-0.20
SYNTHETIC,dgpA/n500,B,copula,posterior,path,trajectory,hajek,-0.31,-0.25
```

- The plug-in chooses B and the posterior chooses A. The reference gain is 0.05. The pair is conditional. There is no planned denominator.
- With `--score-error 0.005`, the baseline can tie. The switch becomes unresolved. With `--gold-error 0.025` alone the switch remains definite and a strict benefit is unresolved.
- Delete the first row. No linked contrast should survive. Replace its source with clt to test cross-pass contamination.
- Set both reference values to −0.2 in both groups. The switch now has equal value. Change just one copy to a conflicting reference. The ID change remains identifiable and its value becomes unresolved.
- To check the limits of a marginal summary, let A beat B by one reference unit. Over five independent task labels use AABBB as original choices. AAABB switches once and improves once. BBAAA switches five times, with three gains and two losses. Both comparisons have the same mean regrets of 0.6 and 0.4. This is a unit-scale illustration, separate from the bounded negative-entropy fixture.

For an independent oracle, generate small integer tables and choose the first maximum directly. For lost labels, enumerate assignments of copies to passes within each ID. For error bounds, enumerate extreme points and compare the smallest and largest possible differences. Check that changing the order of two tied maxima only determines a particular action if the actual order is known.

## Independent regression checks

Run the independent script with assertions enabled. It invokes the application in separate temporary directories and checks input digests. It enumerates 729 score configurations each with known and unknown order, plus 729 anonymous-copy cases. It challenges contradictory evidence, reference rows, impossible regret pairs and rounding. Its final finite matching check for 26,333 histogram pairs is a separate mathematical cross-check. No histogram reconstruction is offered by the CLI.

For a concrete negative control, consider three candidates with two different positive normalized losses of 1 and 0.5. The best has zero loss, so the total would be 1.5 instead of 3. This case now requires exclusion. The corresponding positive fixture uses 1.75 and 1.25, which preserve the difference of 0.5 and give a gain of 0.1 at scale 0.2.
