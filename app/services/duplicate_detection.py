"""Deterministic duplicate-claim detection.

Candidate claims are narrowed in SQL (same customer or policy, incident date
within a 90-day window), then scored in Python. Each candidate triggers a set
of named rules; the score is the sum of the rule weights capped at 100.

Detection never rejects a claim. It flags it for reviewer attention.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.claim import Claim
from app.models.enums import ClaimStatus
from app.repositories.claim_repository import ClaimRepository
from app.utils.time import utcnow

RULE_WEIGHTS: dict[str, int] = {
    "same_policy": 40,
    "same_incident_date": 30,
    "similar_claimed_amount": 15,
    "same_claim_type": 10,
    "same_customer": 5,
}

# Deterministic ordering for explainable output.
RULE_ORDER = tuple(RULE_WEIGHTS)

MATCH_THRESHOLD = 60
AMOUNT_TOLERANCE_RATIO = Decimal("0.05")
MIN_AMOUNT_TOLERANCE = Decimal("10.00")


@dataclass(frozen=True)
class DuplicateMatch:
    claim_id: int
    claim_reference: str
    risk_score: int
    matched_rules: tuple[str, ...]
    status: ClaimStatus
    incident_date: date
    claimed_amount: Decimal


@dataclass(frozen=True)
class DuplicateResult:
    possible_duplicate: bool
    risk_score: int
    matches: tuple[DuplicateMatch, ...]
    checked_at: datetime


class DuplicateDetectionService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.claims = ClaimRepository(db)

    def detect(self, claim: Claim) -> DuplicateResult:
        candidates = self.claims.duplicate_candidates(claim)
        matches: list[DuplicateMatch] = []

        for candidate in candidates:
            triggered: set[str] = set()

            if candidate.policy_id == claim.policy_id:
                triggered.add("same_policy")
            if candidate.customer_id == claim.customer_id:
                triggered.add("same_customer")
            if candidate.incident_date == claim.incident_date:
                triggered.add("same_incident_date")
            if candidate.claim_type == claim.claim_type:
                triggered.add("same_claim_type")
            if self._amounts_similar(claim.claimed_amount, candidate.claimed_amount):
                triggered.add("similar_claimed_amount")

            score = min(100, sum(RULE_WEIGHTS[rule] for rule in triggered))
            if score >= MATCH_THRESHOLD:
                matches.append(
                    DuplicateMatch(
                        claim_id=candidate.id,
                        claim_reference=candidate.claim_reference,
                        risk_score=score,
                        matched_rules=tuple(
                            rule for rule in RULE_ORDER if rule in triggered
                        ),
                        status=candidate.status,
                        incident_date=candidate.incident_date,
                        claimed_amount=candidate.claimed_amount,
                    )
                )

        matches.sort(key=lambda match: (-match.risk_score, match.claim_id))
        return DuplicateResult(
            possible_duplicate=bool(matches),
            risk_score=matches[0].risk_score if matches else 0,
            matches=tuple(matches),
            checked_at=utcnow(),
        )

    def flag(self, claim: Claim) -> DuplicateResult:
        """Persist the latest detection outcome on the claim."""
        result = self.detect(claim)
        claim.duplicate_flag = result.possible_duplicate
        claim.duplicate_risk_score = result.risk_score
        claim.duplicate_checked_at = result.checked_at
        return result

    @staticmethod
    def _amounts_similar(first: Decimal, second: Decimal) -> bool:
        difference = abs(first - second)
        tolerance = max(
            MIN_AMOUNT_TOLERANCE, max(first, second) * AMOUNT_TOLERANCE_RATIO
        )
        return difference <= tolerance
