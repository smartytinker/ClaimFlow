"""Versioned API router.

Route modules are registered here as their phases are implemented, keeping
path prefixes and tags in one place.
"""

from fastapi import APIRouter

api_router = APIRouter()
