"""Seed synthetic demo data.

Usage (from the project root, after migrations):

    python -m scripts.seed_data

Idempotent: if any users already exist, it exits without changing data. All
accounts use synthetic data only. Override the shared demo password with
``SEED_PASSWORD``.
"""

from __future__ import annotations

import os
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.audit_log import AuditLog
from app.models.claim import Claim
from app.models.claim_assignment import ClaimAssignment
from app.models.claim_status_history import ClaimStatusHistory
from app.models.customer import Customer
from app.models.enums import (
    AuditAction,
    ClaimStatus,
    ClaimType,
    PolicyStatus,
    PolicyType,
    UserRole,
)
from app.models.policy import Policy
from app.models.reviewer import Reviewer
from app.models.user import User
from app.utils.time import utcnow

DEMO_PASSWORD = os.environ.get("SEED_PASSWORD", "DemoPass123!")


def _add_history(
    db: Session,
    claim: Claim,
    *,
    customer_user_id: int,
    reviewer_user_id: int | None,
    admin_user_id: int,
) -> None:
    start = claim.submitted_at
    transitions: list[tuple[ClaimStatus | None, ClaimStatus, str]] = [
        (None, ClaimStatus.SUBMITTED, "Claim submitted")
    ]
    final = claim.status
    actor = customer_user_id
    if final in {
        ClaimStatus.UNDER_REVIEW,
        ClaimStatus.APPROVED,
        ClaimStatus.REJECTED,
        ClaimStatus.ADDITIONAL_INFORMATION_REQUIRED,
    }:
        transitions.append(
            (ClaimStatus.SUBMITTED, ClaimStatus.UNDER_REVIEW, "Review started")
        )
        actor = reviewer_user_id or admin_user_id
    if final == ClaimStatus.APPROVED:
        transitions.append(
            (ClaimStatus.UNDER_REVIEW, final, "Coverage confirmed; claim approved")
        )
    elif final == ClaimStatus.REJECTED:
        transitions.append(
            (ClaimStatus.UNDER_REVIEW, final, "Damage is outside policy coverage")
        )
    elif final == ClaimStatus.ADDITIONAL_INFORMATION_REQUIRED:
        transitions.append(
            (
                ClaimStatus.UNDER_REVIEW,
                final,
                "Please upload the repair estimate and police report",
            )
        )
    elif final == ClaimStatus.CANCELLED:
        transitions.append(
            (ClaimStatus.SUBMITTED, final, "Customer withdrew the claim")
        )
        actor = customer_user_id

    for index, (from_status, to_status, reason) in enumerate(transitions):
        db.add(
            ClaimStatusHistory(
                claim_id=claim.id,
                from_status=from_status,
                to_status=to_status,
                changed_by_id=actor,
                changed_at=start + timedelta(hours=index),
                reason=reason,
            )
        )


def seed() -> None:
    db = SessionLocal()
    try:
        if (db.scalar(select(func.count(User.id))) or 0) > 0:
            print("Database already contains users; refusing to seed.")
            return

        now = utcnow()
        password_hash = hash_password(DEMO_PASSWORD)

        admin = User(
            email="admin@claimflow.dev",
            full_name="Avery Admin",
            password_hash=password_hash,
            role=UserRole.ADMIN,
        )
        db.add(admin)
        db.flush()

        reviewer_specs = [
            ("Riley Reviewer", "riley.reviewer@claimflow.dev", "AUTO"),
            ("Jordan Reviewer", "jordan.reviewer@claimflow.dev", "HEALTH"),
        ]
        reviewers: list[Reviewer] = []
        reviewer_users: list[User] = []
        for name, email, specialization in reviewer_specs:
            user = User(
                email=email,
                full_name=name,
                password_hash=password_hash,
                role=UserRole.REVIEWER,
            )
            db.add(user)
            db.flush()
            reviewer = Reviewer(
                user_id=user.id,
                specialization=specialization,
                is_active=True,
            )
            db.add(reviewer)
            db.flush()
            reviewer_users.append(user)
            reviewers.append(reviewer)

        customer_specs = [
            ("Aarav Sharma", "aarav@claimflow.dev", "555-0101"),
            ("Diya Patel", "diya@claimflow.dev", "555-0102"),
            ("Rohan Mehta", "rohan@claimflow.dev", "555-0103"),
        ]
        customers: list[Customer] = []
        customer_users: list[User] = []
        for name, email, phone in customer_specs:
            user = User(
                email=email,
                full_name=name,
                password_hash=password_hash,
                role=UserRole.CUSTOMER,
            )
            db.add(user)
            db.flush()
            customer = Customer(
                user_id=user.id, full_name=name, email=email, phone=phone
            )
            db.add(customer)
            db.flush()
            customer_users.append(user)
            customers.append(customer)
            db.add(
                AuditLog(
                    actor_id=admin.id,
                    action=AuditAction.CUSTOMER_CREATED.value,
                    entity_type="CUSTOMER",
                    entity_id=customer.id,
                    new_values={"email": email, "full_name": name},
                )
            )

        policy_specs = [
            (0, "POL-AUTO-1001", PolicyType.AUTO, Decimal("250000.00")),
            (0, "POL-HOME-1002", PolicyType.HOME, Decimal("400000.00")),
            (1, "POL-HLTH-2001", PolicyType.HEALTH, Decimal("150000.00")),
            (1, "POL-TRVL-2002", PolicyType.TRAVEL, Decimal("50000.00")),
            (2, "POL-AUTO-3001", PolicyType.AUTO, Decimal("200000.00")),
            (2, "POL-LIFE-3002", PolicyType.LIFE, Decimal("750000.00")),
        ]
        policies: list[Policy] = []
        for customer_index, number, policy_type, coverage in policy_specs:
            policy = Policy(
                customer_id=customers[customer_index].id,
                policy_number=number,
                policy_type=policy_type,
                coverage_amount=coverage,
                start_date=date.today() - timedelta(days=180),
                expiry_date=date.today() + timedelta(days=365),
                status=PolicyStatus.ACTIVE,
            )
            db.add(policy)
            db.flush()
            policies.append(policy)
            db.add(
                AuditLog(
                    actor_id=admin.id,
                    action=AuditAction.POLICY_CREATED.value,
                    entity_type="POLICY",
                    entity_id=policy.id,
                    new_values={
                        "policy_number": number,
                        "customer_id": policy.customer_id,
                        "coverage_amount": str(coverage),
                    },
                )
            )

        # (customer index, policy index, type, amount, incident days ago,
        #  status, reviewer index, approved amount)
        claim_specs = [
            (0, 0, ClaimType.AUTO, "2400.00", 20, ClaimStatus.UNDER_REVIEW, 0, None),
            (0, 0, ClaimType.AUTO, "9800.00", 12, ClaimStatus.APPROVED, 0, "9000.00"),
            (0, 1, ClaimType.HOME, "15000.00", 45, ClaimStatus.REJECTED, 1, None),
            (1, 2, ClaimType.HEALTH, "3200.00", 8, ClaimStatus.SUBMITTED, None, None),
            (1, 2, ClaimType.HEALTH, "3200.00", 8, ClaimStatus.SUBMITTED, None, None),
            (
                1,
                3,
                ClaimType.TRAVEL,
                "750.00",
                30,
                ClaimStatus.ADDITIONAL_INFORMATION_REQUIRED,
                0,
                None,
            ),
            (2, 4, ClaimType.AUTO, "12000.00", 60, ClaimStatus.CANCELLED, None, None),
            (2, 4, ClaimType.AUTO, "4500.00", 3, ClaimStatus.UNDER_REVIEW, 1, None),
            (
                2,
                5,
                ClaimType.LIFE,
                "50000.00",
                100,
                ClaimStatus.APPROVED,
                1,
                "45000.00",
            ),
            (0, 0, ClaimType.AUTO, "500.00", 1, ClaimStatus.SUBMITTED, None, None),
        ]

        for index, (
            customer_index,
            policy_index,
            claim_type,
            amount,
            incident_days_ago,
            status,
            reviewer_index,
            approved_amount,
        ) in enumerate(claim_specs, start=1):
            submitted_at = now - timedelta(days=max(0, index - 1))
            reviewer = reviewers[reviewer_index] if reviewer_index is not None else None
            claim = Claim(
                customer_id=customers[customer_index].id,
                policy_id=policies[policy_index].id,
                claim_reference=f"CLM-SEED-{index:04d}",
                claim_type=claim_type,
                description=(
                    "Synthetic demo claim for local development and reporting."
                ),
                claimed_amount=Decimal(amount),
                incident_date=date.today() - timedelta(days=incident_days_ago),
                submitted_at=submitted_at,
                status=status,
                assigned_reviewer_id=reviewer.id if reviewer else None,
                approved_amount=(Decimal(approved_amount) if approved_amount else None),
            )
            db.add(claim)
            db.flush()

            if reviewer is not None:
                db.add(
                    ClaimAssignment(
                        claim_id=claim.id,
                        reviewer_id=reviewer.id,
                        assigned_by_id=admin.id,
                        assigned_at=submitted_at + timedelta(minutes=30),
                        reason="Seed assignment",
                    )
                )
                db.add(
                    AuditLog(
                        actor_id=admin.id,
                        action=AuditAction.CLAIM_ASSIGNED.value,
                        entity_type="CLAIM",
                        entity_id=claim.id,
                        new_values={"assigned_reviewer_id": reviewer.id},
                    )
                )

            _add_history(
                db,
                claim,
                customer_user_id=customer_users[customer_index].id,
                reviewer_user_id=reviewer_users[reviewer_index].id
                if reviewer_index is not None
                else None,
                admin_user_id=admin.id,
            )

            # Make one pair of HEALTH claims exercise duplicate detection.
            if index == 5:
                claim.duplicate_flag = True
                claim.duplicate_risk_score = 100
                claim.duplicate_checked_at = submitted_at

            db.add(
                AuditLog(
                    actor_id=customer_users[customer_index].id,
                    action=AuditAction.CLAIM_CREATED.value,
                    entity_type="CLAIM",
                    entity_id=claim.id,
                    new_values={
                        "claim_reference": claim.claim_reference,
                        "customer_id": claim.customer_id,
                        "policy_id": claim.policy_id,
                        "claimed_amount": str(claim.claimed_amount),
                        "status": ClaimStatus.SUBMITTED.value,
                    },
                )
            )
            if status != ClaimStatus.SUBMITTED:
                final_action = {
                    ClaimStatus.APPROVED: AuditAction.CLAIM_APPROVED,
                    ClaimStatus.REJECTED: AuditAction.CLAIM_REJECTED,
                    ClaimStatus.CANCELLED: AuditAction.CLAIM_CANCELLED,
                }.get(status, AuditAction.CLAIM_STATUS_CHANGED)
                old_status = (
                    ClaimStatus.SUBMITTED
                    if status == ClaimStatus.CANCELLED
                    else ClaimStatus.UNDER_REVIEW
                )
                db.add(
                    AuditLog(
                        actor_id=(
                            reviewer_users[reviewer_index].id
                            if reviewer_index is not None
                            else admin.id
                        ),
                        action=final_action.value,
                        entity_type="CLAIM",
                        entity_id=claim.id,
                        old_values={"status": old_status.value},
                        new_values={
                            "status": status.value,
                            "approved_amount": str(claim.approved_amount)
                            if claim.approved_amount is not None
                            else None,
                        },
                    )
                )

        db.commit()
        print("Seed complete.")
        print(f"  Admin:     admin@claimflow.dev / {DEMO_PASSWORD}")
        print(f"  Reviewer:  riley.reviewer@claimflow.dev / {DEMO_PASSWORD}")
        print(f"  Customer:  aarav@claimflow.dev / {DEMO_PASSWORD}")
        print(
            f"  Customers: {len(customers)}, policies: {len(policies)}, "
            f"claims: {len(claim_specs)}"
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
