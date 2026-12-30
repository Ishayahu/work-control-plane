class ManagementError(Exception):
    """Базовая ошибка административной операции"""

class ObjectNotFoundError(ManagementError):
    """Ошибка при попытке получить несуществующий объект"""
    def __init__(self, entity: str, key: object):
        self.entity = entity
        self.key = key
        super().__init__(f"Entity {entity} with key {key} not found")

class ObjectAlreadyExistsError(ManagementError):
    """Ошибка при попытке создать существующий объект"""
    def __init__(self, entity: str, key: object):
        self.entity = entity
        self.key = key
        super().__init__(f"Entity {entity} with key {key} already exists")

class OperationNotAllowedError(ManagementError):
    """Ошибка при попытке выполнить недопустимую операцию"""