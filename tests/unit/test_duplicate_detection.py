"""Unit tests for duplicate-scoring helpers."""

from decimal import Decimal

from app.services.duplicate_detection import DuplicateDetectionService


def test_amounts_within_tolerance_are_similar() -> None:
    assert DuplicateDetectionService._amounts_similar(
        Decimal("1000.00"), Decimal("1040.00")
    )


def test_amounts_outside_tolerance_are_not_similar() -> None:
    assert not DuplicateDetectionService._amounts_similar(
        Decimal("1000.00"), Decimal("1200.00")
    )


def test_small_amounts_use_minimum_tolerance() -> None:
    assert DuplicateDetectionService._amounts_similar(
        Decimal("20.00"), Decimal("30.00")
    )
    assert not DuplicateDetectionService._amounts_similar(
        Decimal("20.00"), Decimal("31.00")
    )
