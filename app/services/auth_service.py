"""Registration, login and admin user-management business logic."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AuthenticationError, ConflictError, NotFoundError
from app.core.security import (
    hash_password,
    password_needs_rehash,
    verify_password,
)
from app.models.customer import Customer
from app.models.enums import AuditAction, UserRole
from app.models.user import User
from app.repositories.customer_repository import CustomerRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import RegisterRequest
from app.services.audit_service import AuditService


class AuthService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.customers = CustomerRepository(db)
        self.audit = AuditService(db)

    def register_customer(self, payload: RegisterRequest) -> User:
        email = str(payload.email).lower()
        if self.users.get_by_email(email) or self.customers.get_by_email(email):
            raise ConflictError("An account with this email already exists.")

        user = User(
            email=email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            role=UserRole.CUSTOMER,
        )
        self.users.add(user)
        try:
            self.db.flush()
            customer = Customer(
                user_id=user.id,
                full_name=payload.full_name,
                email=email,
                phone=payload.phone,
            )
            self.customers.add(customer)
            self.db.flush()

            self.audit.record(
                actor_id=user.id,
                action=AuditAction.USER_REGISTERED,
                entity_type="USER",
                entity_id=user.id,
                new_values={"email": email, "role": UserRole.CUSTOMER.value},
            )
            self.audit.record(
                actor_id=user.id,
                action=AuditAction.CUSTOMER_CREATED,
                entity_type="CUSTOMER",
                entity_id=customer.id,
                new_values={"email": email, "full_name": payload.full_name},
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("An account with this email already exists.") from exc

        self.db.refresh(user)
        return user

    def authenticate(self, email: str, password: str) -> User:
        user = self.users.get_by_email(str(email).lower())
        if user is None or not verify_password(password, user.password_hash):
            raise AuthenticationError("Invalid email or password.")
        if not user.is_active:
            raise AuthenticationError("Account is inactive.")

        if password_needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
            self.db.commit()

        return user

    def list_users(
        self,
        *,
        role: UserRole | None,
        is_active: bool | None,
        limit: int,
        offset: int,
    ) -> tuple[list[User], int]:
        return self.users.list(
            role=role, is_active=is_active, limit=limit, offset=offset
        )

    def set_user_active(self, *, actor: User, user_id: int, is_active: bool) -> User:
        user = self.users.get(user_id)
        if user is None:
            raise NotFoundError("User not found.")

        if user.id == actor.id and not is_active:
            raise ConflictError("You cannot deactivate your own account.")

        if user.role == UserRole.ADMIN and not is_active:
            other_admins = self.users.count_active_admins(exclude_user_id=user.id)
            if other_admins == 0:
                raise ConflictError("At least one active administrator is required.")

        previous = user.is_active
        user.is_active = is_active
        self.audit.record(
            actor_id=actor.id,
            action=AuditAction.USER_STATUS_CHANGED,
            entity_type="USER",
            entity_id=user.id,
            old_values={"is_active": previous},
            new_values={"is_active": is_active},
        )
        self.db.commit()
        self.db.refresh(user)
        return user
