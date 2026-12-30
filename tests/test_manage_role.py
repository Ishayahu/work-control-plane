import argparse
import unittest
from unittest.mock import Mock, patch

from sqlalchemy.orm import Session

from src.db import Role
from src.manage import manage_role, build_parser
from src.management.errors import ObjectNotFoundError, OperationNotAllowedError


class ManageRoleTests(unittest.TestCase):
    def setUp(self):
        self.session = Mock(spec=Session)

    def test_list(self):
        with patch("src.manage.role_list", return_value=[Role(name="editor")]) as fn:
            self.assertEqual(manage_role(self.session, argparse.Namespace(action="list")), ["editor"])
            fn.assert_called_once_with(self.session)

    def test_create(self):
        with patch("src.manage.role_create", return_value=Role(name="editor")) as fn:
            self.assertEqual(manage_role(self.session, argparse.Namespace(action="create", name="editor")), ["Role 'editor' created"])
            fn.assert_called_once_with(self.session, "editor")

    def test_show(self):
        with patch("src.manage.role_show", return_value=["read"]) as fn:
            self.assertEqual(manage_role(self.session, argparse.Namespace(action="show", name="editor")), ["read"])
            fn.assert_called_once_with(self.session, "editor")

    def test_grant_and_revoke(self):
        for action, message in (("grant", "has permission"), ("revoke", "has no permission")):
            with self.subTest(action=action), patch(f"src.manage.role_{action}_permission") as fn:
                args = argparse.Namespace(action=action, name="editor", permission="read")
                self.assertEqual(manage_role(self.session, args), [f"Role 'editor' {message} 'read'"])
                fn.assert_called_once_with(self.session, "editor", "read")

    def test_unknown_action(self):
        with self.assertRaises(OperationNotAllowedError):
            manage_role(self.session, argparse.Namespace(action="unknown"))

    def test_propagates_management_error(self):
        error = ObjectNotFoundError("Role", "missing")
        with patch("src.manage.role_show", side_effect=error):
            with self.assertRaises(ObjectNotFoundError) as ctx:
                manage_role(self.session, argparse.Namespace(action="show", name="missing"))
        self.assertIs(ctx.exception, error)

    def test_parser_strips_role_arguments(self):
        parser = build_parser()
        for action in ("create", "show", "grant", "revoke"):
            with self.subTest(action=action):
                argv = ["role", action, " editor "]
                if action in ("grant", "revoke"):
                    argv.append(" read ")
                args = parser.parse_args(argv)
                self.assertEqual(args.name, "editor")
                if action in ("grant", "revoke"):
                    self.assertEqual(args.permission, "read")
