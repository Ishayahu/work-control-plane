import contextlib
import io
import sys
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from src.db import User, Family, FamilyMembership, Role
from src.management.users import user_create, user_list, user_families
from src.management.families import family_create, family_list, family_find, family_members, family_add_member, family_set_role, family_remove_member
from src.management.errors import ObjectNotFoundError, ObjectAlreadyExistsError, OperationNotAllowedError
from src.management.roles import role_create
import src.manage as cli
from test_management import DatabaseTest


class FamilyTests(DatabaseTest):
    def setUp(self):
        super().setUp()
        role_create(self.s, "admin")
        role_create(self.s, "user")
        self.u = user_create(self.s, " Alice ")
        self.f = family_create(self.s, " Home ", self.u.id)

    def test_create_and_queries(self):
        other = user_create(self.s, "Bob", self.f.id)
        self.assertEqual(user_list(self.s), [(self.u.id, "Alice"), (other.id, "Bob")])
        self.assertEqual(family_list(self.s), [(self.f.id, "Home")])
        self.assertEqual(family_find(self.s, self.u.id), [(self.f.id, "Home", "admin")])
        self.assertEqual(user_families(self.s, other.id), [(self.f.id, "Home", "user")])
        self.assertEqual(family_members(self.s, self.f.id), [(self.u.id, "Alice", "admin"), (other.id, "Bob", "user")])
        self.s.commit()

    def test_invalid_and_missing(self):
        for fn, args in [(user_create, (" ",)), (user_create, ("x", None, "admin")), (family_create, (" ", self.u.id))]:
            with self.assertRaises(OperationNotAllowedError):
                fn(self.s, *args)
        for fn, args in [(user_list, (-1,)), (user_families, (-1,)), (user_create, ("x", -1)), (family_create, ("x", -1)), (family_add_member, (-1, self.u.id)), (family_add_member, (self.f.id, -1)), (family_set_role, (self.f.id, self.u.id, "missing"))]:
            with self.assertRaises(ObjectNotFoundError):
                fn(self.s, *args)

    def test_membership_and_last_admin(self):
        fid, uid = self.f.id, self.u.id
        for fn, args in [(family_remove_member, (fid, uid)), (family_set_role, (fid, uid, "user"))]:
            with self.assertRaises(OperationNotAllowedError):
                fn(self.s, *args)
        other = user_create(self.s, "Bob")
        family_add_member(self.s, fid, other.id)
        with self.assertRaises(ObjectAlreadyExistsError):
            family_add_member(self.s, fid, other.id)
        family_set_role(self.s, fid, other.id, "admin")
        family_set_role(self.s, fid, uid, "user")
        family_remove_member(self.s, fid, uid)
        self.s.flush()
        self.assertIsNone(self.s.get(FamilyMembership, (uid, fid)))
        self.assertIsNotNone(self.s.get(User, uid))
        self.assertEqual(family_members(self.s, fid), [(other.id, "Bob", "admin")])

    def test_cli(self):
        parser = cli.build_parser()
        fid, uid = str(self.f.id), str(self.u.id)
        for handler, args in [(cli.manage_user, ["user", "find", "--family", fid]), (cli.manage_user, ["user", "find", uid]), (cli.manage_family, ["family", "find", "--user", uid]), (cli.manage_family, ["family", "members", fid])]:
            self.assertEqual(len(handler(self.s, parser.parse_args(args))), 2)


class MainTests(DatabaseTest):
    def run_cli(self, *args):
        old_engine, old_argv = cli.engine, sys.argv
        out, err = io.StringIO(), io.StringIO()
        try:
            cli.engine, sys.argv = self.engine, ["manage", *args]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                result = cli.main()
            return result, out.getvalue(), err.getvalue()
        finally:
            cli.engine, sys.argv = old_engine, old_argv

    def test_commit_and_error(self):
        result, out, err = self.run_cli("role", "create", "editor")
        self.assertEqual(result, 0)
        self.assertIn("editor", out)
        self.assertEqual(err, "")
        with Session(self.engine) as other:
            self.assertIsNotNone(other.get(Role, "editor"))
        result, out, err = self.run_cli("role", "create", "editor")
        self.assertEqual(result, 1)
        self.assertEqual(out, "")
        self.assertTrue(err)

    def test_commit_failure(self):
        with self.engine.begin() as conn:
            conn.execute(text("CREATE TABLE deferred_probe (name text REFERENCES roles(name) DEFERRABLE INITIALLY DEFERRED)"))
            conn.execute(text("CREATE FUNCTION fail_role() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN INSERT INTO deferred_probe VALUES ('missing'); RETURN NEW; END; $$"))
            conn.execute(text("CREATE TRIGGER fail_role AFTER INSERT ON roles FOR EACH ROW EXECUTE FUNCTION fail_role()"))
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), self.assertRaises(IntegrityError):
                self.run_cli("role", "create", "editor")
            with Session(self.engine) as other:
                self.assertIsNone(other.get(Role, "editor"))
        finally:
            with self.engine.begin() as conn:
                conn.execute(text("DROP TRIGGER fail_role ON roles"))
                conn.execute(text("DROP FUNCTION fail_role()"))
                conn.execute(text("DROP TABLE deferred_probe"))
