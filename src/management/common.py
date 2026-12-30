from typing import Any, TypeVar

from sqlalchemy.orm import Session

from src.db import Base
from src.management.errors import ObjectNotFoundError

T = TypeVar("T", bound=Base)


def require_existing(session: Session, model: type[T], key: Any) -> T:
    """Return an ORM instance by primary key or raise ObjectNotFoundError.

    ```mermaid
    flowchart TD
        A["Receive session, model, key"] --> B["instance = session.get(model, key)"]
        B --> C{"instance is None?"}
        C -->|Yes| D["raise ObjectNotFoundError"]
        C -->|No| E["return instance"]
    ```
    """
    instance = session.get(model, key)
    if instance is None:
        raise ObjectNotFoundError(model.__name__, key)
    return instance
