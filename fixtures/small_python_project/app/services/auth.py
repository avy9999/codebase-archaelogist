from app.models.user import User
from app.services import billing


class AuthError(Exception):
    pass


def verify_session(user: User) -> bool:
    if not user.email:
        raise AuthError("User email is required")
    return billing.has_good_standing(user.id)
