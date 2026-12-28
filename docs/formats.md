# Input contract

Only provide trusted local aggregate exports. Keep patient-level data out of this workflow. Use a separate folder for every run and a fresh output folder for every invocation. Never concatenate independent trials sharing a leaf key.

## Native tables

All inputs are UTF-8 CSV with a header. A BOM is accepted. IDs are case-sensitive strings, so `01` and `1` differ. The full relative `dgp` is the leaf key. Backslashes are normalized to slashes. Repeated keys in distinct datasets or regimes need separate calls. Within a leaf, the contract is one unambiguous source pass per source label.

| Format | Required in addition to dataset, dgp, propensity, estimator | Use |
|---|---|---|
| [Comparison](https://github.com/reAIM-Lab/BayesianAFA/blob/c31b05d3c7dca3c886ea1e547524bf99e860ef05/src/value/multistep_ipw.py#L139-L148) | source, group, policy_id, mean | Preferred. Keep gold for value comparisons. Preserve propensity_rows, counts and other context columns when available |
| [Policies](https://github.com/reAIM-Lab/BayesianAFA/blob/c31b05d3c7dca3c886ea1e547524bf99e860ef05/src/value/summarize_multistep.py#L81-L99) | variant, policy_id, mean | Unlinked plug-in copies. Declare retained passes before using this for a same-pass conclusion |
| [Ranking](https://github.com/reAIM-Lab/BayesianAFA/blob/c31b05d3c7dca3c886ea1e547524bf99e860ef05/src/value/summarize_multistep.py#L102-L125) | variant, n_policies and regret or regret_norm | Only loss inference, with specific evidence below. No winner names |

One stratum is defined by dataset, propensity, estimator and, if present, propensity_rows. Missing propensity_rows means the regime requires confirmation. Filtering on a missing column fails. Additional recognized columns include run_id, split_id, policy_hash and score. See `common_fields` and `check_metadata` for exact checks. Unrecognized columns are ignored. Adapt renamed columns explicitly and keep original row order. A CSV extension alone does not establish compatibility.

- Raw posterior rows use the requested source and group `posterior`. The baseline uses that same source and group `plugin`. Reference rows have source and group `gold`. The default is copula.
- Use `--variant clt`, `marginal`, `boot` or `boot_total` for a separate contrast. The last uses the boot pass's plug-in and a row with both source and group boot_total. Boot averages rewards across refits. Boot total scores averaged probabilities. CLT and marginal can share the prefix computation, but their outputs and weight draws cannot be assumed identical.
- Retain one entry per ID and method. Exactly repeated linked rows collapse in the primary contrast. Conflicting copies invalidate the pair. The pool diagnostic retains multiplicity. A missing or nonfinite required score excludes a leaf. A missing reference can still permit an ID comparison before finite-gold filtering.

## Native run folder

The [driver](https://github.com/reAIM-Lab/BayesianAFA/blob/c31b05d3c7dca3c886ea1e547524bf99e860ef05/scripts/eval_multistep_policies.sh#L195-L304) defines the layout. Passing a CSV with `--run DIR` associates it with that run at the user's assertion.

| File | Evidence |
|---|---|
| `dgps.tsv` | Eight columns, no header. DGP ID, dataset, comma-separated sizes, prevalence, seed, policy file, count, rollouts. Every size contributes one planned leaf |
| `policies/<id>_<dataset>.json` and `<leaf>/policies.json` | Read setups[dataset].policies. Compare both copies where present, including feature-group order. Check IDs, initial state and rollouts. Arbitrary embedded paths are never followed |
| `<leaf>/dgp_config.json` | Nominal size, seed, number of policies, model and score where available |
| `<leaf>/<dataset>_m<source>.runconfig.json` | Selected split arguments and consistency with the plan. One shared CLT invocation may lack an individual sidecar |
| `ipw_value/multistep_ipw_comparison.csv` | Aggregate rows only. No trajectories, samples, fitted models or participant identifiers required |

CSV n_train can describe a half-sample while the plan names the full draw. The gold pass can use a larger pool. The tool compares sample counts within the selected contrast. It does not require that these numbers equal the nominal leaf size. The denominator from a plan assumes every listed leaf was intended for the selected regime. Without a plan only observed leaves are enumerated. A malformed plan or unplanned observed key stops the audit.

## Optional evidence

[Example](../examples/SYNTHETIC/evidence.json). Supply `--evidence file.json` only from records you can verify. Each full leaf key maps to an object.

- `variant` is the requested target. `ids` lists the exhaustive original candidate IDs, as strings or integers.
- `plugin` and `target` contain opaque, nonempty strings for run, version, split, definitions, initial, reward, costs, weighting, sample and reference. Compare each token within a leaf only. Derive them independently from provenance. Never fill unknowns with a common placeholder. Omit unknown fields. Weighting denotes the intended regime. Numerical weights may still differ. A reference conflict blocks value claims.
- `passes` declares the exact retained plug-in passes. For policy summaries this attests that each listed pass contributed one row per intended ID with no substitutions. The checker verifies counts. For more than one pass it considers every assignment consistent with the unlabelled copies. The target must be represented.
- Ranking summaries require a **single** matching pass, the original IDs and full context. Here the evidence also attests that these exact IDs survived both finite filters once each, with a common reference vector, valid nonnegative tie tolerance and equal normalization, if used. The CSV cannot verify this on its own. Supply positive `span` only if known. Missing ties never imply uniqueness. Use --loss-error in units of the loss column being consumed.

`confirmed` means choice comparability under the supplied declarations. `conditional` needs additional assumptions listed in unverified and notes. `incompatible` records an observed contradiction. `insufficient` records missing or unusable evidence. The benefit field is separate. The tool does not authenticate a declaration, a split or a figure. Retain the original inputs, evidence file, program version and command for reproduction.

## Additional consistency checks in 0.1.1

The raw comparison checks the declared plug-in pass list against observed sources when supplied. A missing pass or an undeclared pass contradicts an exact list. Where present, task identifiers, initial panels and missing rates must agree across rows, including the reference. Compare feature lists, actions and acquisition counts within each policy ID. These checks cannot establish that an opaque ID has the same definition in files without this information.

Use either two ordinary regrets or two normalized regrets. A loss column missing on just one side is withheld from analysis along with the pair. If both columns are complete, the ordinary column is primary. The error radius applies only to the primary column. The normalized column then serves as a consistency check on the common scale. Independently rounded secondary columns can cause conservative exclusions. Re-export at full precision if available.

For a positive common span, normalized regrets over all n distinct retained policies sum to n and at least one is zero. With two policies the possible values are 0 and 2. With three, two different positive values must sum to 3. The code checks necessary constraints with small numerical slack for scale and total checks. It cannot reconstruct the unchosen policies or verify the declared common reference from two losses alone.
