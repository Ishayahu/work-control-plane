import unittest
from unittest.mock import Mock, patch, MagicMock
from sqlalchemy.orm import Session
from src.db import User, Family, Role, FamilyMembership
from src.management.users import user_create, user_list, user_families
from src.management.families import family_create, family_list, family_find, family_members, family_add_member, family_set_role, family_remove_member
from src.management.errors import ObjectNotFoundError, ObjectAlreadyExistsError, OperationNotAllowedError
from src.manage import main, manage_user, manage_family, build_parser


class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.s = Mock(spec=Session)
        self.s.get.side_effect = lambda model, key: model()
        self.s.scalar.return_value = 1
        self.s.execute.return_value = [(1, "name")]

    def tearDown(self):
        self.s.commit.assert_not_called()
        self.s.rollback.assert_not_called()

    def test_user_create(self):
        for family, role in ((None, None), (1, None), (1, "admin")):
            with self.subTest(family=family, role=role):
                self.s.reset_mock()
                user = user_create(self.s, " name ", family, role)
                self.assertEqual(user.name, "name")
                self.s.flush.assert_called_once()
                self.assertEqual(self.s.add.call_count, 1 if family is None else 2)
                if family is not None:
                    membership = self.s.add.call_args.args[0]
                    self.assertEqual(membership.role, role or "user")

    def test_invalid_user(self):
        for name, family, role in (("", None, None), ("x", None, "admin"), ("x", 1, " ")):
            with self.assertRaises(OperationNotAllowedError):
                user_create(self.s, name, family, role)
        self.s.add.assert_not_called()

    def test_queries(self):
        for fn, args in ((user_list, ()), (user_list, (1,)), (user_families, (1,)),
                         (family_list, ()), (family_find, (1,)), (family_members, (1,))):
            with self.subTest(fn=fn.__name__, args=args):
                self.assertEqual(fn(self.s, *args), [(1, "name")])

    def test_missing_references(self):
        self.s.get.side_effect = None
        self.s.get.return_value = None
        for fn, args in ((user_list, (1,)), (user_families, (1,)), (user_create, ("x", 1)),
                         (family_create, ("x", 1))):
            with self.assertRaises(ObjectNotFoundError):
                fn(self.s, *args)
        self.s.add.assert_not_called()

    def test_family_create(self):
        family = family_create(self.s, " home ", 1)
        self.assertEqual(family.name, "home")
        self.s.flush.assert_called_once()
        self.assertEqual(self.s.add.call_args.args[0].role, "admin")

    def test_empty_family(self):
        with self.assertRaises(OperationNotAllowedError):
            family_create(self.s, " ", 1)
        self.s.add.assert_not_called()

    def test_add_member(self):
        self.s.get.side_effect = [User(), Role(), None]
        family_add_member(self.s, 1, 2)
        member = self.s.add.call_args.args[0]
        self.assertEqual((member.family_id, member.user_id, member.role), (1, 2, "user"))

    def test_duplicate_member(self):
        with self.assertRaises(ObjectAlreadyExistsError):
            family_add_member(self.s, 1, 2)
        self.s.add.assert_not_called()

    def test_missing_family(self):
        self.s.scalar.return_value = None
        with self.assertRaises(ObjectNotFoundError):
            family_add_member(self.s, 1, 2)

    def test_last_admin(self):
        member = FamilyMembership(role="admin")
        for fn, args in ((family_remove_member, (1, 2)), (family_set_role, (1, 2, "user"))):
            self.s.get.side_effect = lambda model, key: member if model is FamilyMembership else model()
            self.s.scalar.side_effect = [1, None]
            with self.assertRaises(OperationNotAllowedError):
                fn(self.s, *args)
            self.assertEqual(member.role, "admin")
        self.s.delete.assert_not_called()

    def test_change_and_remove(self):
        member = FamilyMembership(role="admin")
        self.s.get.side_effect = lambda model, key: member if model is FamilyMembership else model()
        family_set_role(self.s, 1, 2, "user")
        self.assertEqual(member.role, "user")
        family_remove_member(self.s, 1, 2)
        self.s.delete.assert_called_once_with(member)

    def test_cli_find_and_membership(self):
        parser = build_parser()
        cases = [
            (manage_user, ["user", "find", "--family", "1"], "user_list", (1,)),
            (manage_user, ["user", "find", "2"], "user_families", (2,)),
            (manage_family, ["family", "find", "--user", "2"], "family_find", (2,)),
            (manage_family, ["family", "add-member", "--family", "1", "--user", "2"], "family_add_member", (1, 2, "user")),
            (manage_family, ["family", "set-role", "--family", "1", "--user", "2", "--role", "admin"], "family_set_role", (1, 2, "admin")),
            (manage_family, ["family", "remove-member", "--family", "1", "--user", "2"], "family_remove_member", (1, 2)),
        ]
        for handler, argv, name, args in cases:
            with self.subTest(argv=argv), patch("src.manage." + name, return_value=[]) as fn:
                self.assertIsInstance(handler(self.s, parser.parse_args(argv)), list)
                fn.assert_called_once_with(self.s, *args)


class MainTests(unittest.TestCase):
    def test_transaction_output(self):
        for failure in (None, OperationNotAllowedError("bad"), RuntimeError("commit failed")):
            with self.subTest(failure=failure), patch("sys.argv", ["manage", "role", "list"]), patch("src.manage.Session") as factory, patch("src.manage.manage_role", return_value=["success"]) as handler, patch("builtins.print") as output:
                session = factory.return_value.__enter__.return_value
                transaction = session.begin.return_value
                def exit_transaction(*args):
                    output.assert_not_called()
                    if isinstance(failure, RuntimeError):
                        raise failure
                    return False
                transaction.__exit__.side_effect = exit_transaction
                if isinstance(failure, OperationNotAllowedError):
                    handler.side_effect = failure
                    self.assertEqual(main(), 1)
                    self.assertIn("Ошибка", output.call_args.args[0])
                elif failure:
                    with self.assertRaises(RuntimeError):
                        main()
                    output.assert_not_called()
                else:
                    self.assertEqual(main(), 0)
                    output.assert_called_once_with("success")
