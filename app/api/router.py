"""Versioned API router.

Route modules are registered here as their phases are implemented, keeping
path prefixes and tags in one place.
"""

from fastapi import APIRouter

from app.api.routes import (
    audit,
    auth,
    claims,
    customers,
    policies,
    reports,
    reviewers,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(customers.router)
api_router.include_router(policies.router)
api_router.include_router(claims.router)
api_router.include_router(reviewers.router)
api_router.include_router(reports.router)
api_router.include_router(audit.router)
