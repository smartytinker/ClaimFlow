"""Domain enumerations shared by models, schemas and services."""

from enum import StrEnum

from sqlalchemy import Enum


class UserRole(StrEnum):
    ADMIN = "ADMIN"
    REVIEWER = "REVIEWER"
    CUSTOMER = "CUSTOMER"


class PolicyType(StrEnum):
    AUTO = "AUTO"
    HEALTH = "HEALTH"
    HOME = "HOME"
    LIFE = "LIFE"
    TRAVEL = "TRAVEL"
    OTHER = "OTHER"


class PolicyStatus(StrEnum):
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"


class ClaimType(StrEnum):
    AUTO = "AUTO"
    HEALTH = "HEALTH"
    HOME = "HOME"
    LIFE = "LIFE"
    TRAVEL = "TRAVEL"
    OTHER = "OTHER"


class ClaimStatus(StrEnum):
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    ADDITIONAL_INFORMATION_REQUIRED = "ADDITIONAL_INFORMATION_REQUIRED"
    CANCELLED = "CANCELLED"


class AuditAction(StrEnum):
    USER_REGISTERED = "USER_REGISTERED"
    USER_STATUS_CHANGED = "USER_STATUS_CHANGED"
    REVIEWER_CREATED = "REVIEWER_CREATED"
    CUSTOMER_CREATED = "CUSTOMER_CREATED"
    CUSTOMER_UPDATED = "CUSTOMER_UPDATED"
    POLICY_CREATED = "POLICY_CREATED"
    POLICY_UPDATED = "POLICY_UPDATED"
    CLAIM_CREATED = "CLAIM_CREATED"
    CLAIM_UPDATED = "CLAIM_UPDATED"
    CLAIM_ASSIGNED = "CLAIM_ASSIGNED"
    CLAIM_REASSIGNED = "CLAIM_REASSIGNED"
    CLAIM_STATUS_CHANGED = "CLAIM_STATUS_CHANGED"
    CLAIM_APPROVED = "CLAIM_APPROVED"
    CLAIM_REJECTED = "CLAIM_REJECTED"
    CLAIM_CANCELLED = "CLAIM_CANCELLED"
    REVIEWER_UPDATED = "REVIEWER_UPDATED"


def enum_type(enum_cls: type[StrEnum], name: str) -> Enum:
    """Portable enum column type.

    Values are stored as readable strings in a VARCHAR with a CHECK
    constraint. This avoids PostgreSQL native enum migrations (adding values
    to a native enum requires special DDL) while retaining validation.
    """
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        length=40,
    )
