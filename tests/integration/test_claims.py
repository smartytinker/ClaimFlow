"""Integration tests for claim submission, retrieval and updates."""

from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.models.user import User
from tests.helpers import create_claim, create_policy, today

pytestmark = pytest.mark.integration


@pytest.fixture
def policy(client: TestClient, admin_headers, customer_user: User) -> dict:
    return create_policy(client, admin_headers, customer_id=customer_user.customer.id)


@pytest.fixture
def submitted_claim(client: TestClient, customer_headers, policy: dict) -> dict:
    return create_claim(client, customer_headers, policy_id=policy["id"])


def test_customer_submits_claim(
    client: TestClient, customer_headers, policy: dict, customer_user: User
) -> None:
    claim = create_claim(
        client,
        customer_headers,
        policy_id=policy["id"],
        claimed_amount="2500.00",
    )

    assert claim["status"] == "SUBMITTED"
    assert claim["customer_id"] == customer_user.customer.id
    assert claim["policy_id"] == policy["id"]
    assert claim["claim_reference"].startswith("CLM-")
    assert Decimal(claim["claimed_amount"]) == Decimal("2500.00")
    assert claim["duplicate_flag"] is False
    assert claim["assigned_reviewer_id"] is None


def test_negative_claim_amount_is_rejected(
    client: TestClient, customer_headers, policy: dict
) -> None:
    response = client.post(
        "/api/v1/claims",
        json={
            "policy_id": policy["id"],
            "claim_type": "AUTO",
            "description": "Negative amount should never be accepted.",
            "claimed_amount": "-100.00",
            "incident_date": (today() - timedelta(days=1)).isoformat(),
        },
        headers=customer_headers,
    )

    assert response.status_code == 422


def test_claim_requires_policy_belonging_to_customer(
    client: TestClient,
    admin_headers,
    customer_headers,
    other_customer_user: User,
) -> None:
    foreign_policy = create_policy(
        client, admin_headers, customer_id=other_customer_user.customer.id
    )

    response = client.post(
        "/api/v1/claims",
        json={
            "policy_id": foreign_policy["id"],
            "claim_type": "AUTO",
            "description": "Trying to use a policy that belongs to someone else.",
            "claimed_amount": "1000.00",
            "incident_date": (today() - timedelta(days=1)).isoformat(),
        },
        headers=customer_headers,
    )

    assert response.status_code == 422
    assert "belong" in response.json()["error"]["message"]


def test_claim_requires_active_policy(
    client: TestClient, admin_headers, customer_headers, customer_user: User
) -> None:
    policy = create_policy(
        client,
        admin_headers,
        customer_id=customer_user.customer.id,
        status="CANCELLED",
    )

    response = client.post(
        "/api/v1/claims",
        json={
            "policy_id": policy["id"],
            "claim_type": "AUTO",
            "description": "A cancelled policy must not accept new claims.",
            "claimed_amount": "1000.00",
            "incident_date": (today() - timedelta(days=1)).isoformat(),
        },
        headers=customer_headers,
    )

    assert response.status_code == 422
    assert "not active" in response.json()["error"]["message"]


def test_claim_rejects_expired_policy(
    client: TestClient, admin_headers, customer_headers, customer_user: User
) -> None:
    policy = create_policy(
        client,
        admin_headers,
        customer_id=customer_user.customer.id,
        status="EXPIRED",
    )

    response = client.post(
        "/api/v1/claims",
        json={
            "policy_id": policy["id"],
            "claim_type": "AUTO",
            "description": "An expired policy must not accept new claims.",
            "claimed_amount": "1000.00",
            "incident_date": (today() - timedelta(days=1)).isoformat(),
        },
        headers=customer_headers,
    )

    assert response.status_code == 422
    assert "not active" in response.json()["error"]["message"]


def test_claim_requires_existing_policy(client: TestClient, customer_headers) -> None:
    response = client.post(
        "/api/v1/claims",
        json={
            "policy_id": 999999,
            "claim_type": "AUTO",
            "description": "Reference to a policy that does not exist.",
            "claimed_amount": "1000.00",
            "incident_date": (today() - timedelta(days=1)).isoformat(),
        },
        headers=customer_headers,
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_incident_date_must_be_within_coverage(
    client: TestClient, customer_headers, policy: dict
) -> None:
    response = client.post(
        "/api/v1/claims",
        json={
            "policy_id": policy["id"],
            "claim_type": "AUTO",
            "description": "Incident happened before the policy started.",
            "claimed_amount": "1000.00",
            "incident_date": (today() - timedelta(days=365 * 2)).isoformat(),
        },
        headers=customer_headers,
    )

    assert response.status_code == 422
    assert "coverage period" in response.json()["error"]["message"]


def test_incident_date_cannot_be_in_the_future(
    client: TestClient, customer_headers, policy: dict
) -> None:
    response = client.post(
        "/api/v1/claims",
        json={
            "policy_id": policy["id"],
            "claim_type": "AUTO",
            "description": "Future incidents cannot have occurred yet.",
            "claimed_amount": "1000.00",
            "incident_date": (today() + timedelta(days=5)).isoformat(),
        },
        headers=customer_headers,
    )

    assert response.status_code == 422


def test_reviewer_cannot_create_claim(
    client: TestClient, reviewer_headers, policy: dict
) -> None:
    response = client.post(
        "/api/v1/claims",
        json={
            "policy_id": policy["id"],
            "claim_type": "AUTO",
            "description": "Reviewers submit no claims in this system.",
            "claimed_amount": "1000.00",
            "incident_date": (today() - timedelta(days=1)).isoformat(),
        },
        headers=reviewer_headers,
    )

    assert response.status_code == 403


def test_admin_must_specify_customer(client: TestClient, admin_headers, policy) -> None:
    response = client.post(
        "/api/v1/claims",
        json={
            "policy_id": policy["id"],
            "claim_type": "AUTO",
            "description": "Admin submitting without a customer reference.",
            "claimed_amount": "1000.00",
            "incident_date": (today() - timedelta(days=1)).isoformat(),
        },
        headers=admin_headers,
    )

    assert response.status_code == 422


def test_admin_can_submit_on_behalf_of_customer(
    client: TestClient, admin_headers, policy: dict, customer_user: User
) -> None:
    response = client.post(
        "/api/v1/claims",
        json={
            "customer_id": customer_user.customer.id,
            "policy_id": policy["id"],
            "claim_type": "AUTO",
            "description": (
                "Claim submitted by an administrator on behalf of a customer."
            ),
            "claimed_amount": "1000.00",
            "incident_date": (today() - timedelta(days=1)).isoformat(),
        },
        headers=admin_headers,
    )

    assert response.status_code == 201
    assert response.json()["customer_id"] == customer_user.customer.id


def test_claim_retrieval_is_scoped(
    client: TestClient,
    submitted_claim: dict,
    customer_headers,
    other_customer_headers,
    reviewer_headers,
    admin_headers,
) -> None:
    url = f"/api/v1/claims/{submitted_claim['id']}"

    assert client.get(url, headers=customer_headers).status_code == 200
    assert client.get(url, headers=admin_headers).status_code == 200
    assert client.get(url, headers=other_customer_headers).status_code == 403
    # The reviewer has no assignment for this claim.
    assert client.get(url, headers=reviewer_headers).status_code == 403


def test_customer_updates_own_submitted_claim(
    client: TestClient, submitted_claim: dict, customer_headers
) -> None:
    response = client.patch(
        f"/api/v1/claims/{submitted_claim['id']}",
        json={"description": "Updated description with corrected details."},
        headers=customer_headers,
    )

    assert response.status_code == 200
    assert response.json()["description"].startswith("Updated description")


def test_claim_update_cannot_inject_status(
    client: TestClient, submitted_claim: dict, customer_headers
) -> None:
    response = client.patch(
        f"/api/v1/claims/{submitted_claim['id']}",
        json={"status": "APPROVED"},
        headers=customer_headers,
    )

    assert response.status_code == 422


def test_other_customer_cannot_update_claim(
    client: TestClient, submitted_claim: dict, other_customer_headers
) -> None:
    response = client.patch(
        f"/api/v1/claims/{submitted_claim['id']}",
        json={"description": "Trying to edit a claim I do not own."},
        headers=other_customer_headers,
    )

    assert response.status_code == 403


def test_reviewer_cannot_patch_claim(
    client: TestClient,
    submitted_claim: dict,
    reviewer_headers,
    admin_headers,
    reviewer_user: User,
) -> None:
    assign = client.post(
        f"/api/v1/claims/{submitted_claim['id']}/assign",
        json={"reviewer_id": reviewer_user.reviewer.id},
        headers=admin_headers,
    )
    assert assign.status_code == 200

    response = client.patch(
        f"/api/v1/claims/{submitted_claim['id']}",
        json={"description": "Reviewer should use transitions instead."},
        headers=reviewer_headers,
    )

    assert response.status_code == 403


def test_claim_list_filters_and_pagination(
    client: TestClient, customer_headers, policy: dict
) -> None:
    for amount, incident_offset in (("100.00", 3), ("200.00", 4), ("300.00", 5)):
        create_claim(
            client,
            customer_headers,
            policy_id=policy["id"],
            claimed_amount=amount,
            incident_date=today() - timedelta(days=incident_offset),
        )

    response = client.get(
        "/api/v1/claims",
        params={
            "limit": 2,
            "offset": 0,
            "sort_by": "claimed_amount",
            "sort_order": "asc",
        },
        headers=customer_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert len(body["items"]) == 2
    assert body["items"][0]["claimed_amount"] == "100.00"
    assert body["items"][1]["claimed_amount"] == "200.00"


def test_claim_list_filter_by_status(
    client: TestClient, submitted_claim: dict, customer_headers
) -> None:
    response = client.get(
        "/api/v1/claims",
        params={"status": "APPROVED"},
        headers=customer_headers,
    )

    assert response.status_code == 200
    assert response.json()["total"] == 0

    response = client.get(
        "/api/v1/claims",
        params={"status": "SUBMITTED"},
        headers=customer_headers,
    )
    assert response.json()["total"] == 1


def test_duplicate_claim_is_flagged_and_explained(
    client: TestClient, customer_headers, policy: dict
) -> None:
    first = create_claim(
        client,
        customer_headers,
        policy_id=policy["id"],
        claimed_amount="1500.00",
        incident_date=today() - timedelta(days=2),
    )
    second = create_claim(
        client,
        customer_headers,
        policy_id=policy["id"],
        claimed_amount="1500.00",
        incident_date=today() - timedelta(days=2),
    )

    assert second["duplicate_flag"] is True
    assert second["duplicate_risk_score"] >= 50

    response = client.get(
        f"/api/v1/claims/{second['id']}/duplicates", headers=customer_headers
    )

    assert response.status_code == 200
    body = response.json()
    assert body["possible_duplicate"] is True
    assert body["matches"][0]["claim_reference"] == first["claim_reference"]
    assert {"same_policy", "same_incident_date"}.issubset(
        set(body["matches"][0]["matched_rules"])
    )


def test_claim_history_contains_submission(
    client: TestClient, submitted_claim: dict, customer_headers
) -> None:
    response = client.get(
        f"/api/v1/claims/{submitted_claim['id']}/history",
        headers=customer_headers,
    )

    assert response.status_code == 200
    history = response.json()
    assert len(history) == 1
    assert history[0]["from_status"] is None
    assert history[0]["to_status"] == "SUBMITTED"
