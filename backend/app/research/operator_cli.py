"""Manage synthetic Researcher access from an authenticated operator environment."""

import argparse

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, create_engine, update

from app.core.config import settings
from app.core.db import engine
from app.models import User
from app.research.accounts import (
    account_for_update,
    create_researcher,
    issue_invitation,
    revoke_sessions,
)
from app.research.models import ResearchAccountEvent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["invite", "reset", "disable"])
    parser.add_argument("email")
    args = parser.parse_args()
    try:
        email = TypeAdapter(EmailStr).validate_python(args.email)
    except ValidationError:
        parser.error("Enter a valid Researcher email address.")
    operator_url = settings.RESEARCH_OPERATOR_DATABASE_URL
    if operator_url is None and settings.FASTAPI_ENV != "development":
        parser.error(
            "Configure RESEARCH_OPERATOR_DATABASE_URL with the restricted operator login."
        )

    with Session(
        create_engine(str(operator_url)) if operator_url else engine
    ) as session:
        connection = session.connection()
        if (
            operator_url
            and connection.execute(
                text("""
            SELECT EXISTS (
                SELECT FROM unnest(ARRAY['researchproject', 'researchconversation', 'researchmessage'])
                    AS protected(name)
                WHERE has_table_privilege(name, 'SELECT, INSERT, UPDATE, DELETE, TRUNCATE')
                    OR has_any_column_privilege(name, 'SELECT, INSERT, UPDATE')
            )
        """)
            ).scalar_one()
        ):
            parser.error(
                "The provisioning login has access to Research Project content."
            )
        principal = connection.execute(text("SELECT session_user")).scalar_one()
        if args.action == "invite":
            try:
                account = create_researcher(session, email)
            except IntegrityError:
                parser.error("This Researcher email is already in use.")
        else:
            found_account = account_for_update(session, email)
            if found_account is None:
                parser.error("Researcher account not found.")
            account = found_account
            session.exec(
                update(User)
                .where(col(User.id) == account.user_id)
                .values(is_active=False)
            )
            revoke_sessions(session, account.user_id)

        token = None
        if args.action == "disable":
            account.invitation_digest = None
            account.invitation_expires_at = None
        else:
            token = issue_invitation(account)
        session.add(
            ResearchAccountEvent(
                user_id=account.user_id, operator=principal, action=args.action
            )
        )
        try:
            session.commit()
        except IntegrityError:
            parser.error(
                "Could not provision this account. The email may already be in use."
            )
    if token:
        print(token)  # noqa: T201 - private operator output for delivery to the Researcher


if __name__ == "__main__":
    main()
