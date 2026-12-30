import unittest
from unittest.mock import Mock, call

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db import Role, RolePermission
from src.management.common import require_existing
from src.management.errors import (
    ObjectAlreadyExistsError,
    ObjectNotFoundError,
    OperationNotAllowedError,
)
from src.management.roles import role_create, role_grant_permission, role_revoke_permission, role_list, role_show


class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.session = Mock(spec=Session)

    def tearDown(self):
        self.session.commit.assert_not_called()
        self.session.rollback.assert_not_called()
        self.session.flush.assert_not_called()

    def test_require_existing_returns_instance(self):
        role = Role(name="editor")
        self.session.get.return_value = role
        self.assertIs(require_existing(self.session, Role, "editor"), role)
        self.session.get.assert_called_once_with(Role, "editor")

    def test_require_existing_missing(self):
        self.session.get.return_value = None
        with self.assertRaises(ObjectNotFoundError) as ctx:
            require_existing(self.session, Role, "missing")
        self.assertEqual(ctx.exception.entity, "Role")
        self.assertEqual(ctx.exception.key, "missing")

    def test_require_existing_composite_key(self):
        key = ("editor", "read")
        permission = RolePermission(role=key[0], permission=key[1])
        self.session.get.return_value = permission
        self.assertIs(require_existing(self.session, RolePermission, key), permission)
        self.session.get.assert_called_once_with(RolePermission, key)

    def test_require_existing_propagates_database_error(self):
        error = RuntimeError("database failure")
        self.session.get.side_effect = error
        with self.assertRaises(RuntimeError) as ctx:
            require_existing(self.session, Role, "editor")
        self.assertIs(ctx.exception, error)

    def test_role_create_normalizes_and_adds(self):
        self.session.get.return_value = None
        role = role_create(self.session, "  editor  ")
        self.assertIsInstance(role, Role)
        self.assertEqual(role.name, "editor")
        self.session.get.assert_called_once_with(Role, "editor")
        self.session.add.assert_called_once_with(role)

    def test_role_create_rejects_empty_names(self):
        for name in ("", " ", "\t\n"):
            with self.subTest(name=name):
                with self.assertRaises(OperationNotAllowedError):
                    role_create(self.session, name)
        self.session.get.assert_not_called()
        self.session.add.assert_not_called()

    def test_role_create_rejects_duplicate(self):
        self.session.get.return_value = Role(name="editor")
        with self.assertRaises(ObjectAlreadyExistsError) as ctx:
            role_create(self.session, " editor ")
        self.assertEqual(ctx.exception.entity, "Role")
        self.assertEqual(ctx.exception.key, "editor")
        self.session.get.assert_called_once_with(Role, "editor")
        self.session.add.assert_not_called()

    def test_permission_operations_reject_empty_arguments(self):
        for operation in (role_grant_permission, role_revoke_permission):
            for name, permission in (("", "read"), ("editor", ""), (" ", " ")):
                with self.subTest(operation=operation.__name__, name=name, permission=permission):
                    with self.assertRaises(OperationNotAllowedError):
                        operation(self.session, name, permission)
        self.session.get.assert_not_called()
        self.session.add.assert_not_called()
        self.session.delete.assert_not_called()

    def test_permission_operations_reject_missing_role(self):
        for operation in (role_grant_permission, role_revoke_permission):
            with self.subTest(operation=operation.__name__):
                self.session.reset_mock()
                self.session.get.return_value = None
                with self.assertRaises(ObjectNotFoundError):
                    operation(self.session, "editor", "read")
                self.session.get.assert_called_once_with(Role, "editor")
                self.session.add.assert_not_called()
                self.session.delete.assert_not_called()

    def test_grant_adds_missing_permission(self):
        self.session.get.side_effect = [Role(name="editor"), None]
        self.assertIsNone(role_grant_permission(self.session, " editor ", " read "))
        self.assertEqual(self.session.get.call_args_list, [
            call(Role, "editor"), call(RolePermission, ("editor", "read"))
        ])
        self.session.add.assert_called_once()
        instance = self.session.add.call_args.args[0]
        self.assertIsInstance(instance, RolePermission)
        self.assertEqual((instance.role, instance.permission), ("editor", "read"))
        self.session.delete.assert_not_called()

    def test_grant_existing_permission_is_noop(self):
        self.session.get.side_effect = [
            Role(name="editor"), RolePermission(role="editor", permission="read")
        ]
        self.assertIsNone(role_grant_permission(self.session, "editor", "read"))
        self.session.add.assert_not_called()
        self.session.delete.assert_not_called()

    def test_revoke_existing_permission(self):
        instance = RolePermission(role="editor", permission="read")
        self.session.get.side_effect = [Role(name="editor"), instance]
        self.assertIsNone(role_revoke_permission(self.session, " editor ", " read "))
        self.assertEqual(self.session.get.call_args_list, [
            call(Role, "editor"), call(RolePermission, ("editor", "read"))
        ])
        self.session.delete.assert_called_once_with(instance)
        self.session.add.assert_not_called()

    def test_revoke_missing_permission_is_noop(self):
        self.session.get.side_effect = [Role(name="editor"), None]
        self.assertIsNone(role_revoke_permission(self.session, "editor", "read"))
        self.session.delete.assert_not_called()
        self.session.add.assert_not_called()

    def test_role_list_returns_instances_in_query_order(self):
        roles = [Role(name="admin"), Role(name="editor")]
        self.session.scalars.return_value = iter(roles)
        result = role_list(self.session)
        self.assertEqual(result, roles)
        self.session.scalars.assert_called_once()
        statement = self.session.scalars.call_args.args[0]
        self.assertTrue(statement.compare(select(Role).order_by(Role.name)))
        self.session.add.assert_not_called()
        self.session.delete.assert_not_called()

    def test_role_list_empty(self):
        self.session.scalars.return_value = iter(())
        self.assertEqual(role_list(self.session), [])
        self.session.scalars.assert_called_once()

    def test_role_show_returns_sorted_permission_names(self):
        self.session.get.return_value = Role(name="editor")
        self.session.scalars.return_value = iter(["read", "write"])
        self.assertEqual(role_show(self.session, " editor "), ["read", "write"])
        self.session.get.assert_called_once_with(Role, "editor")
        self.session.scalars.assert_called_once()
        statement = self.session.scalars.call_args.args[0]
        expected = (select(RolePermission.permission)
                    .where(RolePermission.role == "editor")
                    .order_by(RolePermission.permission))
        self.assertTrue(statement.compare(expected))
        self.session.add.assert_not_called()
        self.session.delete.assert_not_called()

    def test_role_show_no_permissions(self):
        self.session.get.return_value = Role(name="editor")
        self.session.scalars.return_value = iter(())
        self.assertEqual(role_show(self.session, "editor"), [])

    def test_role_show_missing_role(self):
        self.session.get.return_value = None
        with self.assertRaises(ObjectNotFoundError):
            role_show(self.session, "missing")
        self.session.scalars.assert_not_called()

    def test_role_show_empty_name(self):
        for name in ("", " ", "\t\n"):
            with self.subTest(name=name):
                with self.assertRaises(OperationNotAllowedError):
                    role_show(self.session, name)
        self.session.get.assert_not_called()
        self.session.scalars.assert_not_called()


if __name__ == "__main__":
    unittest.main()
