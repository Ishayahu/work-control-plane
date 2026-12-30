from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db import Family, FamilyMembership, Role, User
from src.management.common import require_existing
from src.management.errors import ObjectAlreadyExistsError, OperationNotAllowedError
from src.management.users import user_list, user_families


def family_list(session: Session) -> list[tuple]:
    """Return family IDs and names."""
    return [tuple(row) for row in session.execute(select(Family.id, Family.name).order_by(Family.id))]


def family_find(session: Session, user_id: int) -> list[tuple]:
    """Return families of an existing user."""
    return user_families(session, user_id)


def family_members(session: Session, family_id: int) -> list[tuple]:
    """Return members and their roles."""
    return user_list(session, family_id)


def family_create(session: Session, name: str, admin_id: int) -> Family:
    """Create a family and its initial administrator atomically.

    ```mermaid
    flowchart TD
        A[Strip name] --> B{Empty?}
        B -->|Yes| X[Raise error]
        B -->|No| C[Require user and admin role]
        C --> D[Add family and flush for ID]
        D --> E[Add admin membership]
        E --> F[Return family]
    ```
    """
    name = name.strip()
    if not name:
        raise OperationNotAllowedError("Family name must not be empty")
    require_existing(session, User, admin_id)
    require_existing(session, Role, "admin")
    family = Family(name=name)
    session.add(family)
    session.flush()
    session.add(FamilyMembership(user_id=admin_id, family_id=family.id, role="admin"))
    return family


def _lock_family(session: Session, family_id: int) -> None:
    """Serialize membership changes for the same family."""
    from src.management.errors import ObjectNotFoundError
    if session.scalar(select(Family.id).where(Family.id == family_id).with_for_update()) is None:
        raise ObjectNotFoundError("Family", family_id)


def family_add_member(session: Session, family_id: int, user_id: int, role: str = "user") -> None:
    """Add a new membership after validating its references.

    ```mermaid
    flowchart TD
        A[Lock family and require user and role] --> B{Membership exists?}
        B -->|Yes| X[Raise duplicate error]
        B -->|No| C[Add membership]
    ```
    """
    _lock_family(session, family_id)
    require_existing(session, User, user_id)
    role = role.strip()
    require_existing(session, Role, role)
    key = (user_id, family_id)
    if session.get(FamilyMembership, key) is not None:
        raise ObjectAlreadyExistsError("FamilyMembership", key)
    session.add(FamilyMembership(user_id=user_id, family_id=family_id, role=role))


def _change_membership(session: Session, family_id: int, user_id: int, role: str | None) -> None:
    """Change or remove membership while preserving an administrator.

    ```mermaid
    flowchart TD
        A[Lock family and require user and membership] --> B{New role supplied?}
        B -->|Yes| C[Require role]
        B -->|No| D{Removing admin privileges?}
        C --> D
        D -->|Yes| E{Another admin exists?}
        E -->|No| X[Raise error]
        E -->|Yes| F{Remove membership?}
        D -->|No| F
        F -->|Yes| G[Delete membership]
        F -->|No| H[Assign role]
    ```
    """
    _lock_family(session, family_id)
    require_existing(session, User, user_id)
    membership = require_existing(session, FamilyMembership, (user_id, family_id))
    if role is not None:
        role = role.strip()
        require_existing(session, Role, role)
    if membership.role == "admin" and role != "admin":
        other = session.scalar(select(FamilyMembership.user_id).where(
            FamilyMembership.family_id == family_id,
            FamilyMembership.role == "admin",
            FamilyMembership.user_id != user_id).limit(1))
        if other is None:
            raise OperationNotAllowedError("Cannot remove the last family administrator")
    if role is None:
        session.delete(membership)
    else:
        membership.role = role


def family_set_role(session: Session, family_id: int, user_id: int, role: str) -> None:
    """Assign a membership role."""
    _change_membership(session, family_id, user_id, role)


def family_remove_member(session: Session, family_id: int, user_id: int) -> None:
    """Remove membership, not the user."""
    _change_membership(session, family_id, user_id, None)
