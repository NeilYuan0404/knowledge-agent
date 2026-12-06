from secrets import token_urlsafe
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, SecretStr
from sqlmodel import col, delete, select

from app import crud
from app.api.deps import SessionDep
from app.core.config import settings
from app.core.security import get_password_hash, verify_password
from app.models import User, get_datetime_utc
from app.research.accounts import (
    SESSION_COOKIE,
    SESSION_LIFETIME,
    account_for_update,
    secret_digest,
)
from app.research.models import ResearchAccount, ResearchSession

router = APIRouter(tags=["research-auth"])
SessionCookie = Annotated[
    str | None, Cookie(alias=SESSION_COOKIE, include_in_schema=False)
]


class Enrollment(BaseModel):
    token: Annotated[SecretStr, Field(min_length=43, max_length=43)]
    password: Annotated[SecretStr, Field(min_length=12, max_length=128)]


class Login(BaseModel):
    email: EmailStr
    password: Annotated[SecretStr, Field(min_length=1, max_length=128)]


def require_origin(request: Request) -> None:
    trusted_origins = {settings.FRONTEND_HOST.rstrip("/")}
    if settings.FASTAPI_ENV == "development":
        trusted_origins.add(str(request.base_url).rstrip("/"))
    if request.headers.get("origin") not in trusted_origins:
        raise HTTPException(403, "Invalid request origin")


SameOrigin = Depends(require_origin)


def get_researcher_id(
    session: SessionDep,
    token: SessionCookie = None,
    x_researcher_id: Annotated[UUID | None, Header()] = None,
) -> UUID:
    if token:
        researcher_id = session.exec(
            select(ResearchSession.user_id)
            .join(User, col(User.id) == ResearchSession.user_id)
            .where(
                ResearchSession.token_digest == secret_digest(token),
                ResearchSession.expires_at > get_datetime_utc(),
                col(User.is_active).is_(True),
                col(User.is_superuser).is_(False),
            )
        ).first()
        if researcher_id and (
            x_researcher_id is None or x_researcher_id == researcher_id
        ):
            return researcher_id
    raise HTTPException(401, "Sign in to Research OS")


ResearcherId = Annotated[UUID, Depends(get_researcher_id)]


@router.get("/session")
def check_session(researcher: ResearcherId) -> UUID:
    return researcher


@router.post("/enroll", status_code=204, dependencies=[SameOrigin])
def enroll(body: Enrollment, session: SessionDep) -> None:
    account = session.exec(
        select(ResearchAccount)
        .where(
            ResearchAccount.invitation_digest
            == secret_digest(body.token.get_secret_value())
        )
        .with_for_update()
    ).first()
    if (
        account is None
        or account.invitation_expires_at is None
        or account.invitation_expires_at <= get_datetime_utc()
    ):
        raise HTTPException(400, "Invalid or expired invitation")

    user = session.get_one(User, account.user_id)
    user.hashed_password = get_password_hash(body.password.get_secret_value())
    user.is_active = True
    account.invitation_digest = None
    account.invitation_expires_at = None
    session.commit()


@router.post("/login", status_code=204, dependencies=[SameOrigin])
def login(body: Login, session: SessionDep, response: Response) -> None:
    account = account_for_update(session, body.email)
    user = session.get_one(User, account.user_id) if account else None
    verified, new_hash = verify_password(
        body.password.get_secret_value(),
        user.hashed_password if user else crud.DUMMY_HASH,
    )
    if not user or not user.is_active or not verified:
        raise HTTPException(401, "Invalid sign-in")
    if new_hash:
        user.hashed_password = new_hash

    now = get_datetime_utc()
    session.exec(
        delete(ResearchSession).where(
            col(ResearchSession.user_id) == user.id,
            col(ResearchSession.expires_at) <= now,
        )
    )
    token = token_urlsafe(32)
    session.add(
        ResearchSession(
            token_digest=secret_digest(token),
            user_id=user.id,
            expires_at=now + SESSION_LIFETIME,
        )
    )
    session.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path=f"{settings.API_V1_STR}/research",
        httponly=True,
        secure=settings.FASTAPI_ENV != "development",
        samesite="strict",
    )


@router.post("/logout", status_code=204, dependencies=[SameOrigin])
def logout(
    session: SessionDep,
    response: Response,
    _researcher: ResearcherId,
    token: SessionCookie = None,
) -> None:
    if token:
        session.exec(
            delete(ResearchSession).where(
                col(ResearchSession.token_digest) == secret_digest(token)
            )
        )
        session.commit()
    response.delete_cookie(
        SESSION_COOKIE,
        path=f"{settings.API_V1_STR}/research",
        httponly=True,
        secure=settings.FASTAPI_ENV != "development",
        samesite="strict",
    )
