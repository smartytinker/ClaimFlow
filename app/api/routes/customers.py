"""Customer endpoints."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_roles
from app.db.session import get_db
from app.models.customer import Customer
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.common import Page
from app.schemas.customer import CustomerCreate, CustomerRead, CustomerUpdate
from app.services.customer_service import CustomerService

router = APIRouter(prefix="/customers", tags=["Customers"])


@router.post(
    "",
    response_model=CustomerRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a customer (admin only)",
)
def create_customer(
    payload: CustomerCreate,
    actor: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Customer:
    return CustomerService(db).create(actor=actor, payload=payload)


@router.get("", response_model=Page[CustomerRead], summary="List customers")
def list_customers(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Page[CustomerRead]:
    customers, total = CustomerService(db).list_for_actor(
        actor=actor, limit=limit, offset=offset
    )
    return Page(
        items=[CustomerRead.model_validate(customer) for customer in customers],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{customer_id}", response_model=CustomerRead, summary="Get a customer")
def get_customer(
    customer_id: int,
    actor: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Customer:
    return CustomerService(db).get_for_actor(customer_id, actor)


@router.patch(
    "/{customer_id}",
    response_model=CustomerRead,
    summary="Update permitted customer fields (admin only)",
)
def update_customer(
    customer_id: int,
    payload: CustomerUpdate,
    actor: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> Customer:
    return CustomerService(db).update(
        actor=actor, customer_id=customer_id, payload=payload
    )
