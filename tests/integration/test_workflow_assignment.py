"""Integration tests for assignments and the claim workflow."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.models.user import User
from tests.helpers import create_claim, create_policy, create_reviewer

pytestmark = pytest.mark.integration


@pytest.fixture
def policy(client: TestClient, admin_headers, customer_user: User) -> dict:
    return create_policy(client, admin_headers, customer_id=customer_user.customer.id)


@pytest.fixture
def claim(client: TestClient, customer_headers, policy: dict) -> dict:
    return create_claim(client, customer_headers, policy_id=policy["id"])


@pytest.fixture
def assigned_claim(
    client: TestClient, admin_headers, reviewer_user: User, claim: dict
) -> dict:
    response = client.post(
        f"/api/v1/claims/{claim['id']}/assign",
        json={"reviewer_id": reviewer_user.reviewer.id},
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


def second_reviewer_headers(client: TestClient, admin_headers) -> tuple[dict, dict]:
    reviewer = create_reviewer(
        client,
        admin_headers,
        email="second.reviewer@claimflow.dev",
        full_name="Second Reviewer",
    )
    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "second.reviewer@claimflow.dev",
            "password": "ReviewerPass123!",
        },
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return reviewer, {"Authorization": f"Bearer {token}"}


def test_assign_claim_to_reviewer(
    client: TestClient, assigned_claim: dict, reviewer_user: User
) -> None:
    assert assigned_claim["assigned_reviewer_id"] == reviewer_user.reviewer.id


def test_reviewer_can_view_assigned_claim(
    client: TestClient, assigned_claim: dict, reviewer_headers
) -> None:
    response = client.get(
        f"/api/v1/claims/{assigned_claim['id']}", headers=reviewer_headers
    )

    assert response.status_code == 200
    listed = client.get("/api/v1/claims", headers=reviewer_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1


def test_auto_assignment_prefers_least_loaded_reviewer(
    client: TestClient,
    admin_headers,
    customer_headers,
    policy: dict,
    reviewer_user: User,
) -> None:
    second, _ = second_reviewer_headers(client, admin_headers)

    first_claim = create_claim(client, customer_headers, policy_id=policy["id"])
    first_assignment = client.post(
        f"/api/v1/claims/{first_claim['id']}/assign",
        json={},
        headers=admin_headers,
    )
    assert first_assignment.status_code == 200
    assert first_assignment.json()["assigned_reviewer_id"] == reviewer_user.reviewer.id

    second_claim = create_claim(
        client,
        customer_headers,
        policy_id=policy["id"],
        incident_date=(datetime.now(UTC).date() - timedelta(days=4)),
    )
    second_assignment = client.post(
        f"/api/v1/claims/{second_claim['id']}/assign",
        json={},
        headers=admin_headers,
    )

    assert second_assignment.status_code == 200
    assert second_assignment.json()["assigned_reviewer_id"] == second["id"]


def test_reassign_claim(
    client: TestClient,
    admin_headers,
    assigned_claim: dict,
    reviewer_user: User,
) -> None:
    second, _ = second_reviewer_headers(client, admin_headers)

    response = client.post(
        f"/api/v1/claims/{assigned_claim['id']}/assign",
        json={"reviewer_id": second["id"], "reason": "Workload balancing"},
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["assigned_reviewer_id"] == second["id"]

    history = client.get(
        f"/api/v1/claims/{assigned_claim['id']}/assignments",
        headers=admin_headers,
    )
    assert history.status_code == 200
    assert len(history.json()) == 2
    assert history.json()[0]["unassigned_at"] is not None


def test_reviewer_workload_endpoint(
    client: TestClient, admin_headers, assigned_claim: dict, reviewer_user: User
) -> None:
    response = client.get("/api/v1/reports/reviewer-workload", headers=admin_headers)

    assert response.status_code == 200
    row = next(
        item
        for item in response.json()
        if item["reviewer_id"] == reviewer_user.reviewer.id
    )
    assert row["active_claims"] == 1


def test_reviewer_workflow_approval(
    client: TestClient,
    assigned_claim: dict,
    reviewer_headers,
    admin_headers,
    customer_headers,
) -> None:
    claim_id = assigned_claim["id"]

    review = client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={"to_status": "UNDER_REVIEW"},
        headers=reviewer_headers,
    )
    assert review.status_code == 200
    assert review.json()["status"] == "UNDER_REVIEW"

    approval = client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={"to_status": "APPROVED", "approved_amount": "1200.00"},
        headers=reviewer_headers,
    )
    assert approval.status_code == 200
    assert approval.json()["status"] == "APPROVED"
    assert approval.json()["approved_amount"] == "1200.00"

    history = client.get(f"/api/v1/claims/{claim_id}/history", headers=customer_headers)
    assert [entry["to_status"] for entry in history.json()] == [
        "SUBMITTED",
        "UNDER_REVIEW",
        "APPROVED",
    ]

    audit = client.get(
        "/api/v1/audit-logs",
        params={"entity_type": "CLAIM", "entity_id": claim_id},
        headers=admin_headers,
    )
    actions = {item["action"] for item in audit.json()["items"]}
    assert {"CLAIM_CREATED", "CLAIM_ASSIGNED", "CLAIM_APPROVED"}.issubset(actions)


def test_approval_defaults_to_claimed_amount(
    client: TestClient, assigned_claim: dict, reviewer_headers
) -> None:
    claim_id = assigned_claim["id"]
    client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={"to_status": "UNDER_REVIEW"},
        headers=reviewer_headers,
    )

    response = client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={"to_status": "APPROVED"},
        headers=reviewer_headers,
    )

    assert response.status_code == 200
    assert response.json()["approved_amount"] == "1500.00"


def test_approved_amount_cannot_exceed_claim(
    client: TestClient, assigned_claim: dict, reviewer_headers
) -> None:
    claim_id = assigned_claim["id"]
    client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={"to_status": "UNDER_REVIEW"},
        headers=reviewer_headers,
    )

    response = client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={"to_status": "APPROVED", "approved_amount": "9999.00"},
        headers=reviewer_headers,
    )

    assert response.status_code == 422


def test_invalid_transition_is_rejected(
    client: TestClient, claim: dict, admin_headers
) -> None:
    response = client.post(
        f"/api/v1/claims/{claim['id']}/transition",
        json={"to_status": "APPROVED"},
        headers=admin_headers,
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_transition"


def test_unassigned_reviewer_cannot_transition(
    client: TestClient, claim: dict, reviewer_headers
) -> None:
    response = client.post(
        f"/api/v1/claims/{claim['id']}/transition",
        json={"to_status": "UNDER_REVIEW"},
        headers=reviewer_headers,
    )

    assert response.status_code == 403


def test_other_reviewer_cannot_process_claim(
    client: TestClient, assigned_claim: dict, admin_headers
) -> None:
    _, other_headers = second_reviewer_headers(client, admin_headers)

    response = client.post(
        f"/api/v1/claims/{assigned_claim['id']}/transition",
        json={"to_status": "UNDER_REVIEW"},
        headers=other_headers,
    )

    assert response.status_code == 403


def test_customer_cannot_start_review(
    client: TestClient, claim: dict, customer_headers
) -> None:
    response = client.post(
        f"/api/v1/claims/{claim['id']}/transition",
        json={"to_status": "UNDER_REVIEW"},
        headers=customer_headers,
    )

    assert response.status_code == 403


def test_customer_cancels_own_submitted_claim(
    client: TestClient, claim: dict, customer_headers
) -> None:
    missing_reason = client.post(
        f"/api/v1/claims/{claim['id']}/transition",
        json={"to_status": "CANCELLED"},
        headers=customer_headers,
    )
    assert missing_reason.status_code == 422

    response = client.post(
        f"/api/v1/claims/{claim['id']}/transition",
        json={"to_status": "CANCELLED", "reason": "No longer needed"},
        headers=customer_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"


def test_customer_cannot_cancel_claim_under_review(
    client: TestClient, assigned_claim: dict, reviewer_headers, customer_headers
) -> None:
    client.post(
        f"/api/v1/claims/{assigned_claim['id']}/transition",
        json={"to_status": "UNDER_REVIEW"},
        headers=reviewer_headers,
    )

    response = client.post(
        f"/api/v1/claims/{assigned_claim['id']}/transition",
        json={"to_status": "CANCELLED", "reason": "Changed my mind"},
        headers=customer_headers,
    )

    assert response.status_code == 403


def test_admin_can_cancel_claim_under_review(
    client: TestClient, assigned_claim: dict, reviewer_headers, admin_headers
) -> None:
    client.post(
        f"/api/v1/claims/{assigned_claim['id']}/transition",
        json={"to_status": "UNDER_REVIEW"},
        headers=reviewer_headers,
    )

    response = client.post(
        f"/api/v1/claims/{assigned_claim['id']}/transition",
        json={"to_status": "CANCELLED", "reason": "Duplicate policy"},
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"


def test_rejection_requires_reason(
    client: TestClient, assigned_claim: dict, reviewer_headers
) -> None:
    claim_id = assigned_claim["id"]
    client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={"to_status": "UNDER_REVIEW"},
        headers=reviewer_headers,
    )

    missing = client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={"to_status": "REJECTED"},
        headers=reviewer_headers,
    )
    assert missing.status_code == 422

    rejected = client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={"to_status": "REJECTED", "reason": "Damage not covered"},
        headers=reviewer_headers,
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"
    assert rejected.json()["approved_amount"] is None


def test_additional_information_cycle(
    client: TestClient, assigned_claim: dict, reviewer_headers
) -> None:
    claim_id = assigned_claim["id"]
    client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={"to_status": "UNDER_REVIEW"},
        headers=reviewer_headers,
    )

    request_info = client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={
            "to_status": "ADDITIONAL_INFORMATION_REQUIRED",
            "reason": "Please provide a police report.",
        },
        headers=reviewer_headers,
    )
    assert request_info.status_code == 200

    resume = client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={"to_status": "UNDER_REVIEW"},
        headers=reviewer_headers,
    )
    assert resume.status_code == 200
    assert resume.json()["status"] == "UNDER_REVIEW"


def test_closed_claim_cannot_be_reassigned(
    client: TestClient, assigned_claim: dict, reviewer_headers, admin_headers
) -> None:
    claim_id = assigned_claim["id"]
    client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={"to_status": "UNDER_REVIEW"},
        headers=reviewer_headers,
    )
    client.post(
        f"/api/v1/claims/{claim_id}/transition",
        json={"to_status": "APPROVED"},
        headers=reviewer_headers,
    )

    response = client.post(
        f"/api/v1/claims/{claim_id}/assign",
        json={"reviewer_id": 999999},
        headers=admin_headers,
    )

    assert response.status_code == 409


def test_inactive_reviewer_cannot_be_assigned(
    client: TestClient, claim: dict, admin_headers, reviewer_user: User
) -> None:
    disable = client.patch(
        f"/api/v1/reviewers/{reviewer_user.reviewer.id}",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert disable.status_code == 200

    response = client.post(
        f"/api/v1/claims/{claim['id']}/assign",
        json={"reviewer_id": reviewer_user.reviewer.id},
        headers=admin_headers,
    )

    assert response.status_code == 422


def test_inactive_reviewer_loses_claim_access(
    client: TestClient,
    assigned_claim: dict,
    admin_headers,
    reviewer_headers,
    reviewer_user: User,
) -> None:
    client.patch(
        f"/api/v1/reviewers/{reviewer_user.reviewer.id}",
        json={"is_active": False},
        headers=admin_headers,
    )

    claim_response = client.get(
        f"/api/v1/claims/{assigned_claim['id']}", headers=reviewer_headers
    )
    list_response = client.get("/api/v1/claims", headers=reviewer_headers)

    assert claim_response.status_code == 403
    assert list_response.status_code == 403


def test_reviewer_claim_listing_is_restricted(
    client: TestClient, assigned_claim: dict, reviewer_headers, admin_headers
) -> None:
    second, _ = second_reviewer_headers(client, admin_headers)

    own = client.get(
        f"/api/v1/reviewers/{assigned_claim['assigned_reviewer_id']}/claims",
        headers=reviewer_headers,
    )
    assert own.status_code == 200
    assert own.json()["total"] == 1

    forbidden = client.get(
        f"/api/v1/reviewers/{second['id']}/claims",
        headers=reviewer_headers,
    )
    assert forbidden.status_code == 403
