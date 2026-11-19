"""Domain models.

Importing this package registers every mapper with ``Base.metadata`` for
Alembic autogenerate.
"""

from app.models.audit_log import AuditLog
from app.models.claim import Claim
from app.models.claim_assignment import ClaimAssignment
from app.models.claim_status_history import ClaimStatusHistory
from app.models.customer import Customer
from app.models.policy import Policy
from app.models.reviewer import Reviewer
from app.models.user import User

__all__ = [
    "AuditLog",
    "Claim",
    "ClaimAssignment",
    "ClaimStatusHistory",
    "Customer",
    "Policy",
    "Reviewer",
    "User",
]
