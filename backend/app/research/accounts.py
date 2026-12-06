from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

from sqlmodel import Session, col, delete, select

from app import crud
from app.models import User, get_datetime_utc
from app.research.models import ResearchAccount, ResearchSession

SESSION_LIFETIME = timedelta(hours=12)
INVITATION_LIFETIME = timedelta(hours=24)
SESSION_COOKIE = "research_session"


def secret_digest(secret: str) -> str:
    return sha256(secret.encode()).hexdigest()


def issue_invitation(account: ResearchAccount) -> str:
    token = token_urlsafe(32)
    account.invitation_digest = secret_digest(token)
    account.invitation_expires_at = get_datetime_utc() + INVITATION_LIFETIME
    return token


def researcher_for_update(
    session: Session, email: str
) -> tuple[ResearchAccount, User] | None:
    account = session.exec(
        select(ResearchAccount)
        .join(User)
        .where(User.email == email, col(User.is_superuser).is_(False))
        .with_for_update(of=ResearchAccount)
    ).first()
    if account is None:
        return None
    return account, session.get_one(User, account.user_id)


def revoke_sessions(session: Session, user_id: UUID) -> None:
    session.exec(delete(ResearchSession).where(col(ResearchSession.user_id) == user_id))


def create_researcher(session: Session, email: str) -> ResearchAccount:
    user = User(email=email, is_active=False, hashed_password=crud.DUMMY_HASH)
    session.add(user)
    session.flush()
    account = ResearchAccount(user_id=user.id)
    session.add(account)
    session.flush()
    return account
