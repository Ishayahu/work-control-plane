from sqlalchemy.orm import Session

from src.db import Role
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


def role_grant_permission():
    raise NotImplementedError


def role_revoke_permission():
    raise NotImplementedError
