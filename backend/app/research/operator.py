"""Manage synthetic Researcher access from an authenticated operator environment."""

import argparse
import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.core.db import engine
from app.research.accounts import (
    create_researcher,
    issue_invitation,
    researcher_for_update,
    revoke_sessions,
)
from app.research.models import ResearchAccountEvent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["invite", "reset", "disable"])
    parser.add_argument("email")
    parser.add_argument("--operator", default=getpass.getuser())
    args = parser.parse_args()
    try:
        email = TypeAdapter(EmailStr).validate_python(args.email)
    except ValidationError:
        parser.error("Enter a valid Researcher email address.")
    if not 1 <= len(args.operator.strip()) <= 255:
        parser.error("Enter a named operator identity up to 255 characters.")

    with Session(engine) as session:
        if args.action == "invite":
            try:
                account = create_researcher(session, email)
            except IntegrityError:
                parser.error("This Researcher email is already in use.")
        else:
            result = researcher_for_update(session, email)
            if result is None:
                parser.error("Researcher account not found.")
            account, user = result
            user.is_active = False
            revoke_sessions(session, user.id)

        token = None
        if args.action == "disable":
            account.invitation_digest = None
            account.invitation_expires_at = None
        else:
            token = issue_invitation(account)
        session.add(
            ResearchAccountEvent(
                user_id=account.user_id, operator=args.operator, action=args.action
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
