# Phase Six — provisional portfolio-correlation advisory policy

**Status:** Approved for advisory-only implementation; thresholds provisional.

## Purpose

Provide the human reviewer with a descriptive warning when the candidate
instrument has shown substantial positive historical co-movement with an
instrument already represented in the account portfolio.

Correlation is not a forecast, a causal relationship, a measure of loss by
itself, or proof that two positions are equivalent. A warning is decision
support only.

## Provisional interpretation

| Pearson correlation of aligned returns | Advisory |
| --- | --- |
| Below +0.70, including zero and negative values | No elevated positive-correlation warning |
| +0.70 through below +0.85 | Elevated positive co-movement |
| +0.85 through +1.00 | Strong positive co-movement |

Thresholds are inclusive at +0.70 and +0.85 respectively. Negative correlation
does not trigger a positive-overlap warning and must not be presented as a
guaranteed hedge or evidence of safety.

## Minimum history

The initial policy requires at least **30 aligned one-period returns** for a
classification. This is a conservative operational floor for an initial
informational feature, not a claim of statistical significance or proof of
stability. The sample requirement is explicit and configurable in the policy
function. Results below the minimum, zero-variance results, and other
uncalculable measurements are reported as unavailable, never as zero
correlation.

## Data interpretation

- Compare only the same provider and timeframe.
- Use the existing exact-adjacent-interval synchronized log-return calculation.
- Do not bridge missing intervals.
- Show aligned-return count and history coverage/age alongside warnings.
- Historical correlation is descriptive; it does not guarantee current
  co-movement. No freshness threshold or provider-trust promotion is implied.

## Safety boundary

- Advisory-only: correlation never independently rejects a proposal.
- No correlation-based position sizing or automatic portfolio blocking.
- Existing hard risk controls remain unchanged.
- Human approval remains mandatory; Argentai does not execute orders.
- Insufficient data is visibly unavailable, not a clean bill of health.
- Thresholds and sample floor must be evaluated against demo history before
  any hard policy is considered.
