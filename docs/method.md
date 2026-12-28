# Decision rules

## What is paired

Compare the intended complete candidate set within each task. Look for omissions in both directions. A surviving intersection can select a different policy. A candidate missing from every row is undetectable without a manifest, so observed coverage alone yields conditional results. The pooled diagnostic follows the finite-mean and finite-gold filter in the [summary code](https://github.com/reAIM-Lab/BayesianAFA/blob/c31b05d3c7dca3c886ea1e547524bf99e860ef05/src/value/summarize_multistep.py#L102-L125). It is a sensitivity check, never a replacement for the linked contrast.

The upstream [ranking function](https://github.com/reAIM-Lab/BayesianAFA/blob/c31b05d3c7dca3c886ea1e547524bf99e860ef05/src/value/ranking.py#L35-L56) uses the first maximum. A tolerance on gold differences affects pairwise ranking, not the maximum of estimated scores. Only supply `--ordered` when the CSV preserves the relevant original first-maximum order. Otherwise retain every tied choice. A tied top and a tie among losers have different implications. The fields plugin_top, target_top, unique_change, top_set_change, tie_mode and recorded regrets refer to displayed values. The switch and benefit fields account for the requested error radii. A switch between the same two tied top sets can be entirely order-driven.

## Partial identification

Assign each candidate a closed interval [Lᵢ,Uᵢ] around its displayed score. With unknown order, i can win exactly when Uᵢ ≥ Lⱼ for every other j under independent endpoint choices. Set i at its upper end and the others at their lower ends to see sufficiency. With first-maximum order, strict inequality is required against every earlier row. If a known pass assignment restricts joint choices, an independent box can overstate ambiguity. The linked raw comparison avoids this relaxation.

With anonymous copies and full declared coverage, use each ID's smallest and largest copy, expanded by the per-score error. For unknown cross-ID assignments the extrema are attainable independently. A strictly separated lower endpoint certifies a stable winner. The same winner in every *labelled* pass can also be certified directly even if the unlabelled intervals overlap. No assignment is inferred from row adjacency.

For possible choices P and C, evaluate every pair (i,j) in P × C. Disjoint sets certify a switch. A common singleton certifies no switch. Otherwise the switch can be unknown. For common reference g the loss is R(i) = max g − gᵢ. Therefore R(i) − R(j) = gⱼ − gᵢ. Take the smallest and largest differences across pairs. With error radius b on each g, widen by 2b for distinct IDs. The difference for the same ID is exactly zero. These are deterministic sensitivity bounds, with no sampling model. A known sign can survive uncertainty about both IDs.

For ranking rows, a nonzero loss difference certifies different choices under the stated evidence. Equal exact losses imply identical choices only if the attained value is unique. The implementation uses zero true ties in both rows as a sufficient condition. A positive tie count can reflect tolerance alone. Normalized loss divides by max(g) − mean(g) when that quantity exceeds the upstream floor. A common positive denominator preserves signs. Its value is needed for raw magnitudes. A duplicated candidate can change that denominator. An unavailable normalized value gives no substitute for raw loss. If both columns exist, raw takes priority. Contradictory zero patterns, signs or inconsistent scales at zero error are rejected conservatively.

## Reporting

Each leaf has equal weight. Sizes from one parent DGP may be dependent. These totals need not reproduce the upstream average of per-DGP means. Report first the number of leaves, then the matched subset and its assumptions. Among matched leaves, unchanged, better, worse, equal_switch and unresolved are mutually exclusive. Switch counts overlap the benefit categories. An unknown direction can accompany a definite switch.

With S known switches, A known agreements and N planned tasks, the bounds are S/N through (N−A)/N. No random-missingness assumption is required. Unknowns include all excluded and absent tasks. The stricter line treats conditional matches as unknown. Exact-effect sums and means use only leaves with point-identified raw differences. Bounded sums use their separately reported subset. Neither extrapolates to missing values.

Decimal comparisons use the exported text, with up to 35 significant digits and adjusted decimal exponents from −100 to 100. A zero error setting takes printed measurements literally. Binary floating-point parsing, prior rounding and Monte Carlo error can break that assumption. Use conservative radii. The practical threshold labels size only. It never changes the sign, the switch count or the ranking. No p-values or confidence intervals are calculated.
