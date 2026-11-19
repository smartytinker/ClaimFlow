# Duplicate Claim Detection

ClaimFlow uses deterministic, rule-based duplicate detection. It flags claims
for human review; it never rejects them automatically.

## Pipeline

1. **SQL candidate narrowing.** For a claim, fetch other claims that are:
   - not the same claim,
   - not `CANCELLED`,
   - for the same customer **or** the same policy,
   - with an incident date within ±90 days,
   - ordered newest-first, capped at 200 candidates.

   The `claims(policy_id)`, `claims(customer_id)` and `claims(incident_date)`
   indexes support this step. Narrowing in SQL avoids loading the full claims
   table into Python.

2. **Python scoring.** For each candidate, evaluate five binary rules and sum
   their weights.

| Rule | Weight | Meaning |
| --- | --- | --- |
| `same_policy` | 40 | Same `policy_id` |
| `same_incident_date` | 30 | Identical incident date |
| `similar_claimed_amount` | 15 | Difference ≤ max(10.00, 5% of the larger amount) |
| `same_claim_type` | 10 | Identical claim type |
| `same_customer` | 5 | Same `customer_id` |

The score is capped at 100. Triggered rule names are stored in a set, so a rule
cannot be counted twice, and output order is fixed for deterministic responses.

3. **Threshold.** A candidate is reported when its score is ≥ **60**. The
   overall risk score is the highest match score; 0 means no matches above the
   threshold.

## Examples

Same policy, same date, same amount, same type, same customer:

```
40 + 30 + 15 + 10 + 5 = 100
```

Same policy and type, different date and amount for the same customer:

```
40 + 10 + 5 = 55 → not reported (shared policy/type is weak evidence)
```

Same policy, close amount, same type, different date:

```
40 + 15 + 10 + 5 = 70 → reported
```

Same customer, different policy, same type and close amount:

```
5 + 10 + 15 = 30 → not reported
```

The 60 threshold intentionally requires more than a shared policy (which is
normal for repeat claims) or a shared customer alone.

## Output

`POST /claims` persists:

- `duplicate_flag`
- `duplicate_risk_score`
- `duplicate_checked_at`

`GET /claims/{id}/duplicates` recomputes the check and returns:

```json
{
  "claim_id": 5,
  "possible_duplicate": true,
  "risk_score": 100,
  "matches": [
    {
      "claim_id": 4,
      "claim_reference": "CLM-SEED-0004",
      "risk_score": 100,
      "matched_rules": [
        "same_policy",
        "same_incident_date",
        "similar_claimed_amount",
        "same_claim_type",
        "same_customer"
      ],
      "status": "SUBMITTED",
      "incident_date": "2026-11-12",
      "claimed_amount": "3200.00"
    }
  ],
  "checked_at": "2026-11-19T20:58:41.012060Z"
}
```

## Complexity

- Candidate query: index-assisted, bounded to 200 rows.
- Scoring: **O(c · k)** where `c` is the candidate count (≤200) and `k = 5`
  rules. Set membership and the weight dictionary are O(1) per lookup.
- Memory: O(c) for matches plus the SQLAlchemy result set.
- At larger scale, candidate windows can be tightened or pre-grouped with
  generated signature columns, at the cost of schema and invalidation
  complexity.

## Why not reject automatically?

Insurance claims legitimately repeat for the same policy, customer and even
date. Automatic rejection would create false negatives with financial impact.
The service therefore records an explainable signal for a reviewer, who retains
authority through the existing workflow.

## Limitations

- **Heuristic, not semantic.** Descriptions are not compared; two differently
  worded claims for the same event may score low, while similar descriptions
  for unrelated events are not analyzed.
- **Time window.** Candidates older than 90 days relative to the incident date
  are not considered. Duplicate submissions with a shifted incident date can
  escape.
- **Amount tolerance.** 5% (minimum 10.00) is a business assumption and may not
  fit every claim type.
- **No currency awareness.** All amounts are assumed to be in one currency.
- **Not concurrency-sensitive.** Two simultaneous submissions may both be
  evaluated before the other is committed; the later commit usually catches the
  earlier claim, but there is no serializable duplicate constraint.
- **No learned model.** There is no training data, probability calibration or
  reviewer feedback loop.
- **Flags can go stale.** Detection runs on create/update and on demand; it does
  not periodically re-scan historical claims when policies or data change.
- **Reviewer visibility.** Matches may include claims the reviewer cannot open
  directly; the endpoint exposes identifiers/scores needed for triage, not full
  claim details.

## Tuning

Constants live in `app/services/duplicate_detection.py`:

- `RULE_WEIGHTS`
- `MATCH_THRESHOLD`
- `AMOUNT_TOLERANCE_RATIO`
- `MIN_AMOUNT_TOLERANCE`
- candidate `window_days` (default 90) and `limit` (default 200)

Weights and thresholds are centralized so a future reviewer-disposition
feedback process can calibrate them without touching routes.
