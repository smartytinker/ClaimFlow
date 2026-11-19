"""Customer business logic and access scoping."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models.customer import Customer
from app.models.enums import AuditAction, UserRole
from app.models.user import User
from app.repositories.customer_repository import CustomerRepository
from app.repositories.user_repository import UserRepository
from app.schemas.customer import CustomerCreate, CustomerUpdate
from app.services.audit_service import AuditService


class CustomerService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.customers = CustomerRepository(db)
        self.users = UserRepository(db)
        self.audit = AuditService(db)

    def create(self, *, actor: User, payload: CustomerCreate) -> Customer:
        email = str(payload.email).lower()
        if self.customers.get_by_email(email):
            raise ConflictError("A customer with this email already exists.")
        if self.users.get_by_email(email):
            raise ConflictError(
                "This email is already registered as a customer. "
                "Contact an administrator to link portal access."
            )

        customer = Customer(
            full_name=payload.full_name,
            email=email,
            phone=payload.phone,
        )
        self.customers.add(customer)
        try:
            self.db.flush()
            self.audit.record(
                actor_id=actor.id,
                action=AuditAction.CUSTOMER_CREATED,
                entity_type="CUSTOMER",
                entity_id=customer.id,
                new_values={
                    "full_name": customer.full_name,
                    "email": customer.email,
                    "phone": customer.phone,
                },
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("A customer with this email already exists.") from exc

        self.db.refresh(customer)
        return customer

    def get_for_actor(self, customer_id: int, actor: User) -> Customer:
        customer = self.customers.get(customer_id)
        if customer is None:
            raise NotFoundError("Customer not found.")
        if actor.role == UserRole.CUSTOMER and customer.user_id != actor.id:
            raise ForbiddenError("You may only access your own customer record.")
        return customer

    def list_for_actor(
        self, *, actor: User, limit: int, offset: int
    ) -> tuple[list[Customer], int]:
        if actor.role == UserRole.CUSTOMER:
            customer = self.customers.get_by_user_id(actor.id)
            if customer is None:
                return [], 0
            return [customer], 1
        return self.customers.list(limit=limit, offset=offset)

    def update(
        self, *, actor: User, customer_id: int, payload: CustomerUpdate
    ) -> Customer:
        customer = self.customers.get(customer_id)
        if customer is None:
            raise NotFoundError("Customer not found.")

        changes = payload.model_dump(exclude_unset=True)
        if "email" in changes:
            email = str(changes["email"]).lower()
            existing = self.customers.get_by_email(email)
            if existing is not None and existing.id != customer.id:
                raise ConflictError("A customer with this email already exists.")
            changes["email"] = email

        old_values = {key: getattr(customer, key) for key in changes}
        for key, value in changes.items():
            setattr(customer, key, value)

        self.audit.record(
            actor_id=actor.id,
            action=AuditAction.CUSTOMER_UPDATED,
            entity_type="CUSTOMER",
            entity_id=customer.id,
            old_values=old_values,
            new_values=changes,
        )
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("A customer with this email already exists.") from exc

        self.db.refresh(customer)
        return customer
