from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db import Family, FamilyMembership, Role, User
from src.management.common import require_existing
from src.management.errors import OperationNotAllowedError


def user_list(session: Session, family_id: int | None = None) -> list[tuple]:
    """Return users, optionally restricted to a family with membership roles."""
    if family_id is None:
        return [tuple(row) for row in session.execute(select(User.id, User.name).order_by(User.id))]
    require_existing(session, Family, family_id)
    return [tuple(row) for row in session.execute(
        select(User.id, User.name, FamilyMembership.role)
        .join(FamilyMembership, FamilyMembership.user_id == User.id)
        .where(FamilyMembership.family_id == family_id).order_by(User.id))]


def user_families(session: Session, user_id: int) -> list[tuple]:
    """Return family memberships for an existing user."""
    require_existing(session, User, user_id)
    return [tuple(row) for row in session.execute(
        select(Family.id, Family.name, FamilyMembership.role)
        .join(FamilyMembership, FamilyMembership.family_id == Family.id)
        .where(FamilyMembership.user_id == user_id).order_by(Family.id))]


def user_create(session: Session, name: str, family_id: int | None = None,
                role: str | None = None) -> User:
    """Create a user and optionally assign a family membership.

    ```mermaid
    flowchart TD
        A[Normalize name and role] --> B{Invalid name or role without family?}
        B -->|Yes| X[Raise error]
        B -->|No| C{Family specified?}
        C -->|Yes| D[Require family and role]
        C -->|No| E[Add user and flush for ID]
        D --> E
        E --> F{Family specified?}
        F -->|Yes| G[Add membership]
        G --> H[Return user]
        F -->|No| H
    ```
    """
    name = name.strip()
    role = role.strip() if role is not None else None
    if not name or role == "":
        raise OperationNotAllowedError("Name and supplied role must not be empty")
    if role is not None and family_id is None:
        raise OperationNotAllowedError("Role requires a family")
    if family_id is not None:
        require_existing(session, Family, family_id)
        role = role or "user"
        require_existing(session, Role, role)
    user = User(name=name)
    session.add(user)
    session.flush()
    if family_id is not None:
        session.add(FamilyMembership(user_id=user.id, family_id=family_id, role=role))
    return user
