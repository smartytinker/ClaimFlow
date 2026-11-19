"""FastAPI dependencies for authentication and authorization."""

from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import AuthenticationError, ForbiddenError
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.enums import UserRole
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise AuthenticationError()

    user_id = decode_access_token(credentials.credentials)
    user = db.get(User, user_id)

    if user is None or not user.is_active:
        raise AuthenticationError("Account is inactive or no longer exists.")
    return user


def require_roles(*roles: UserRole) -> Callable[..., User]:
    """Dependency factory enforcing that the current user has one of *roles*."""

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise ForbiddenError("You do not have permission to perform this action.")
        return user

    return checker
