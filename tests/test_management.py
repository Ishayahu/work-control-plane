import os
import unittest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from src.db import Base, Role, RolePermission
from src.management.common import require_existing
from src.management.errors import ObjectAlreadyExistsError, ObjectNotFoundError, OperationNotAllowedError
from src.management.roles import role_create, role_list, role_show, role_grant_permission, role_revoke_permission


class DatabaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(os.environ["WCP_TEST_DATABASE_URL"])
        if cls.engine.url.database != "wcp_test":
            raise RuntimeError("Tests require dedicated wcp_test database")

    def setUp(self):
        Base.metadata.drop_all(self.engine)
        Base.metadata.create_all(self.engine)
        self.s = Session(self.engine)
        self.addCleanup(self.s.close)


class RoleTests(DatabaseTest):
    def test_create_and_lookup(self):
        role = role_create(self.s, " editor ")
        self.assertIs(require_existing(self.s, Role, "editor"), role)
        self.s.commit()
        with Session(self.engine) as other:
            self.assertEqual(other.get(Role, "editor").name, "editor")

    def test_missing_and_duplicate(self):
        with self.assertRaises(ObjectNotFoundError):
            require_existing(self.s, Role, "missing")
        role_create(self.s, "editor")
        with self.assertRaises(ObjectAlreadyExistsError):
            role_create(self.s, "editor")

    def test_invalid(self):
        for fn, args in [(role_create, (" ",)), (role_show, (" ",)),
                         (role_grant_permission, ("", "read")),
                         (role_revoke_permission, ("editor", ""))]:
            with self.assertRaises(OperationNotAllowedError):
                fn(self.s, *args)

    def test_missing_role(self):
        for fn, args in [(role_show, ("missing",)),
                         (role_grant_permission, ("missing", "read")),
                         (role_revoke_permission, ("missing", "read"))]:
            with self.assertRaises(ObjectNotFoundError):
                fn(self.s, *args)

    def test_list_and_permissions(self):
        self.assertEqual(role_list(self.s), [])
        role_create(self.s, "editor")
        role_create(self.s, "admin")
        self.assertEqual([r.name for r in role_list(self.s)], ["admin", "editor"])
        self.assertEqual(role_show(self.s, "editor"), [])
        for role in ("admin", "editor"):
            role_grant_permission(self.s, role, "read")
            role_grant_permission(self.s, role, "read")
        role_grant_permission(self.s, "editor", "write")
        self.assertEqual(role_show(self.s, "editor"), ["read", "write"])
        self.assertEqual(require_existing(self.s, RolePermission, ("admin", "read")).permission, "read")
        role_revoke_permission(self.s, "editor", "read")
        role_revoke_permission(self.s, "editor", "read")
        self.assertEqual(role_show(self.s, "editor"), ["write"])
        self.assertEqual(role_show(self.s, "admin"), ["read"])
        self.s.commit()

    def test_rollback(self):
        role_create(self.s, "editor")
        role_grant_permission(self.s, "editor", "read")
        self.s.rollback()
        self.assertEqual(role_list(self.s), [])

    def test_regrant_in_same_transaction(self):
        role_create(self.s, "editor")
        role_grant_permission(self.s, "editor", "read")
        role_revoke_permission(self.s, "editor", "read")
        role_grant_permission(self.s, "editor", "read")
        self.assertEqual(role_show(self.s, "editor"), ["read"])
        self.s.commit()
