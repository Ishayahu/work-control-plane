from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db import Role, RolePermission
from src.management.common import require_existing
from src.management.errors import ObjectAlreadyExistsError, OperationNotAllowedError


def role_create(session: Session, name: str) -> Role:
    """Create a role without committing the caller's transaction.

    ```mermaid
    flowchart TD
        A["Receive session, name"] --> B["name = name.strip()"]
        B --> C{"Name empty?"}
        C -->|Yes| D["raise OperationNotAllowedError"]
        C -->|No| E["session.get(Role, name)"]
        E --> F{"Role exists?"}
        F -->|Yes| G["raise ObjectAlreadyExistsError"]
        F -->|No| H["Create Role instance"]
        H --> I["session.add(role)"]
        I --> J["return role"]
    ```
    """
    name = name.strip()
    if not name:
        raise OperationNotAllowedError("Role name must not be empty")
    if session.get(Role, name) is not None:
        raise ObjectAlreadyExistsError(Role.__name__, name)
    role = Role(name=name)
    session.add(role)
    return role


def role_grant_permission(session: Session, name: str, permission: str) -> None:
    """Ensure the permission is present in the caller's transaction.

    ```mermaid
    flowchart TD
        A["Receive session, name, permission"] --> B["Strip arguments"]
        B --> C{"Empty argument?"}
        C -->|Yes| D["raise OperationNotAllowedError"]
        C -->|No| E["require_existing(session, Role, name)"]
        E --> P["Flush pending changes"]
        P --> F["session.get(RolePermission, composite key)"]
        F --> G{"Permission exists?"}
        G -->|No| H["Create RolePermission and session.add"]
        H --> I["Return"]
        G -->|Yes| I
    ```
    """
    name = name.strip()
    permission = permission.strip()
    if not name or not permission:
        raise OperationNotAllowedError("Role name and permission must not be empty")
    require_existing(session, Role, name)
    session.flush()  # Resolve pending changes before checking membership.
    instance = session.get(RolePermission, (name, permission))
    if instance is None:
        session.add(RolePermission(role=name, permission=permission))


def role_revoke_permission(session: Session, name: str, permission: str) -> None:
    """Ensure the permission is absent in the caller's transaction.

    ```mermaid
    flowchart TD
        A["Receive session, name, permission"] --> B["Strip arguments"]
        B --> C{"Empty argument?"}
        C -->|Yes| D["raise OperationNotAllowedError"]
        C -->|No| E["require_existing(session, Role, name)"]
        E --> P["Flush pending changes"]
        P --> F["session.get(RolePermission, composite key)"]
        F --> G{"Permission exists?"}
        G -->|Yes| H["session.delete(instance)"]
        H --> I["Return"]
        G -->|No| I
    ```
    """
    name = name.strip()
    permission = permission.strip()
    if not name or not permission:
        raise OperationNotAllowedError("Role name and permission must not be empty")
    require_existing(session, Role, name)
    session.flush()  # Resolve pending changes before checking membership.
    instance = session.get(RolePermission, (name, permission))
    if instance is not None:
        session.delete(instance)


def role_list(session: Session) -> list[Role]:
    """Return roles ordered by name.

    ```mermaid
    flowchart TD
        A["Receive session"] --> B["SELECT Role ORDER BY name"]
        B --> C["Collect ORM instances"]
        C --> D["Return list"]
    ```
    """
    return list(session.scalars(select(Role).order_by(Role.name)))


def role_show(session: Session, name: str) -> list[str]:
    """Return permission names for an existing role, ordered by name.

    ```mermaid
    flowchart TD
        A["Receive session, name"] --> B["name = name.strip()"]
        B --> C{"Name empty?"}
        C -->|Yes| D["raise OperationNotAllowedError"]
        C -->|No| E["require_existing(session, Role, name)"]
        E --> F["SELECT permission WHERE role = name ORDER BY permission"]
        F --> G["Return list of strings"]
    ```
    """
    name = name.strip()
    if not name:
        raise OperationNotAllowedError("Role name must not be empty")
    require_existing(session, Role, name)
    return list(session.scalars(
        select(RolePermission.permission)
        .where(RolePermission.role == name)
        .order_by(RolePermission.permission)
    ))
