import unittest
from src.manage import build_parser, manage_role
from src.management.errors import OperationNotAllowedError
from test_management import DatabaseTest


class RoleCLITests(DatabaseTest):
    def test_commands(self):
        parser = build_parser()
        def run(*args):
            return manage_role(self.s, parser.parse_args(["role", *args]))
        self.assertEqual(run("list"), [])
        self.assertTrue(run("create", " editor "))
        self.assertEqual(run("list"), ["editor"])
        self.assertEqual(run("show", "editor"), [])
        run("grant", "editor", " read ")
        self.assertEqual(run("show", "editor"), ["read"])
        run("revoke", "editor", "read")
        self.assertEqual(run("show", "editor"), [])

    def test_unknown(self):
        from argparse import Namespace
        with self.assertRaises(OperationNotAllowedError):
            manage_role(self.s, Namespace(action="unknown"))
