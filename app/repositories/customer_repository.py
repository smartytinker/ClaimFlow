"""Customer queries."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.customer import Customer


class CustomerRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, customer_id: int) -> Customer | None:
        return self.db.get(Customer, customer_id)

    def get_by_email(self, email: str) -> Customer | None:
        return self.db.scalar(select(Customer).where(Customer.email == email.lower()))

    def get_by_user_id(self, user_id: int) -> Customer | None:
        return self.db.scalar(select(Customer).where(Customer.user_id == user_id))

    def add(self, customer: Customer) -> None:
        self.db.add(customer)

    def list(self, *, limit: int = 20, offset: int = 0) -> tuple[list[Customer], int]:
        total = self.db.scalar(select(func.count(Customer.id))) or 0
        statement = (
            select(Customer)
            .order_by(Customer.created_at.desc(), Customer.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.db.scalars(statement).all()), total
