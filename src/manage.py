"""Local administrative CLI. Run with python -m src.manage."""
import argparse
import sys
from sqlalchemy.orm import Session
from src.db import engine
from src.management.errors import ManagementError, OperationNotAllowedError
from src.management.roles import role_create, role_grant_permission, role_revoke_permission, role_list, role_show
from src.management.users import user_create, user_list, user_families
from src.management.families import family_create, family_list, family_find, family_members, family_add_member, family_set_role, family_remove_member


def _format_rows(headers, rows) -> list[str]:
    return ["\t".join(headers), *("\t".join(map(str, row)) for row in rows)]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Work Control Plane: администрирование")
    # manage.py (section)
    first_level_parser = parser.add_subparsers(dest="section", required=True)
    # manage.py (section)role
    roles_parser = first_level_parser.add_parser("role", help="Роли и разрешения")
    # manage.py (section)role (action)
    roles_action_parser = roles_parser.add_subparsers(dest="action", required=True)
    # manage.py (section)role (action)list
    roles_action_parser.add_parser("list")
    # manage.py (section)role (action)create
    cmd = roles_action_parser.add_parser("create")
    # manage.py (section)role (action)create "name"
    cmd.add_argument("name", type=str.strip)
    # manage.py (section)role (action)grant
    # manage.py (section)role (action)revoke
    for action in ("grant", "revoke"):
        cmd = roles_action_parser.add_parser(action)
        # manage.py (section)role (action)grant|revoke "name"
        cmd.add_argument("name", type=str.strip)
        # manage.py (section)role (action)grant|revoke "name" "permission"
        cmd.add_argument("permission", type=str.strip)
    # manage.py (section)role (action)show
    cmd = roles_action_parser.add_parser("show")
    # manage.py (section)role (action)show "name"
    cmd.add_argument("name", type=str.strip)

    # manage.py (section)user
    users_parser = first_level_parser.add_parser("user", help="Пользователи")
    # manage.py (section)user (action)
    users_action_parser = users_parser.add_subparsers(dest="action", required=True)
    # manage.py (section)user (action)create
    cmd = users_action_parser.add_parser("create")
    # manage.py (section)user (action)create "name"
    cmd.add_argument("name", type=str.strip)
    # manage.py (section)user (action)create "name" --family FAMILY_ID
    cmd.add_argument("--family", type=int, metavar="FAMILY_ID")
    # manage.py (section)user (action)create "name" --family FAMILY_ID --role ROLE
    cmd.add_argument("--role", type=str.strip, metavar="ROLE", help="Только вместе с --family (по умолчанию user)")
    # manage.py (section)user (action)list
    cmd = users_action_parser.add_parser("list")
    # manage.py (section)user (action)list --family FAMILY_ID
    cmd.add_argument("--family", type=int, metavar="FAMILY_ID")
    # manage.py (section)user (action)find
    cmd = users_action_parser.add_parser("find")
    search = cmd.add_mutually_exclusive_group(required=True)
    # ИЛИ
    # manage.py (section)user (action)find "user_id"
    search.add_argument("user_id", type=int, nargs="?")
    # ИЛИ
    # manage.py (section)user (action)find --family FAMILY_ID
    search.add_argument("--family", type=int, metavar="FAMILY_ID")

    # manage.py (section)family
    families_parser = first_level_parser.add_parser("family", help="Семьи и членство")
    # manage.py (section)family (action)
    families_action_parser = families_parser.add_subparsers(dest="action", required=True)
    # manage.py (section)family (action)list
    families_action_parser.add_parser("list")
    # manage.py (section)family (action)create
    cmd = families_action_parser.add_parser("create")
    # manage.py (section)family (action)create "name"
    cmd.add_argument("name", type=str.strip)
    # manage.py (section)family (action)create "name" --admin USER_ID
    cmd.add_argument("--admin", type=int, required=True, metavar="USER_ID")
    # manage.py (section)family (action)find
    cmd = families_action_parser.add_parser("find")
    # manage.py (section)family (action)find --user USER_ID
    cmd.add_argument("--user", required=True, type=int, metavar="USER_ID")
    # manage.py (section)family (action)members
    cmd = families_action_parser.add_parser("members")
    # manage.py (section)family (action)members "family_id"
    cmd.add_argument("family_id", type=int)
    # manage.py (section)family (action)add-member
    cmd = families_action_parser.add_parser("add-member")
    # manage.py (section)family (action)add-member --family INT
    cmd.add_argument("--family", required=True, type=int, metavar="FAMILY_ID")
    # manage.py (section)family (action)add-member --family INT --user INT
    cmd.add_argument("--user", required=True, type=int, metavar="USER_ID")
    # manage.py (section)family (action)add-member --family INT --user INT --role ROLE
    cmd.add_argument("--role", type=str.strip, metavar="ROLE", default="user", help=" (по умолчанию user)")
    # manage.py (section)family (action)set-role --family_id FAMILY_ID --user_id USER_ID --role ROLE
    cmd = families_action_parser.add_parser("set-role")
    cmd.add_argument("--family", required=True, type=int, metavar="FAMILY_ID")
    cmd.add_argument("--user", required=True, type=int, metavar="USER_ID")
    cmd.add_argument("--role", type=str.strip, required=True, metavar="ROLE")
    # manage.py (section)family (action)remove-member --family FAMILY_ID --user USER_ID
    cmd = families_action_parser.add_parser("remove-member")
    cmd.add_argument("--family", required=True, type=int, metavar="FAMILY_ID")
    cmd.add_argument("--user", required=True, type=int, metavar="USER_ID")
    return parser


def manage_role(session: Session, args: argparse.Namespace) -> list[str]:
    match args.action:
        case "list":
            return [role.name for role in role_list(session)]
        case "create":
            role = role_create(session, args.name)
            return [f"Role '{role.name}' created"]
        case "show":
            return role_show(session, args.name)
        case "grant":
            role_grant_permission(session, args.name, args.permission)
            return [f"Role '{args.name}' has permission '{args.permission}'"]
        case "revoke":
            role_revoke_permission(session, args.name, args.permission)
            return [f"Role '{args.name}' has no permission '{args.permission}'"]
        case _:
            raise OperationNotAllowedError(f"Unknown role action: {args.action}")


def manage_user(session: Session, args: argparse.Namespace) -> list[str]:
    match args.action:
        case "list":
            headers = ("USER_ID", "NAME") if args.family is None else ("USER_ID", "NAME", "ROLE")
            return _format_rows(headers, user_list(session, args.family))
        case "find":
            if args.user_id is not None:
                return _format_rows(("FAMILY_ID", "NAME", "ROLE"), user_families(session, args.user_id))
            return _format_rows(("USER_ID", "NAME", "ROLE"), user_list(session, args.family))
        case "create":
            user = user_create(session, args.name, args.family, args.role)
            return [f"Пользователь создан: id={user.id}, имя={user.name}"]
        case _:
            raise OperationNotAllowedError(f"Unknown user action: {args.action}")


def manage_family(session: Session, args: argparse.Namespace) -> list[str]:
    match args.action:
        case "list":
            return _format_rows(("FAMILY_ID", "NAME"), family_list(session))
        case "find":
            return _format_rows(("FAMILY_ID", "NAME", "ROLE"), family_find(session, args.user))
        case "members":
            return _format_rows(("USER_ID", "NAME", "ROLE"), family_members(session, args.family_id))
        case "create":
            family = family_create(session, args.name, args.admin)
            return [f"Семья создана: id={family.id}, название={family.name}; администратор={args.admin}"]
        case "add-member":
            family_add_member(session, args.family, args.user, args.role)
            return ["Участник добавлен"]
        case "set-role":
            family_set_role(session, args.family, args.user, args.role)
            return ["Роль участника изменена"]
        case "remove-member":
            family_remove_member(session, args.family, args.user)
            return ["Участник исключён из семьи (сам пользователь не удалён)"]
        case _:
            raise OperationNotAllowedError(f"Unknown family action: {args.action}")


def main() -> int:
    """Dispatch one transaction and publish output only after commit.

    ```mermaid
    flowchart TD
        A[Parse arguments] --> B[Open session and transaction]
        B --> C[Dispatch and collect messages]
        C --> D[Commit and close]
        D --> E[Print messages and return zero]
        C -->|Exception| F[Rollback and close]
        D -->|Commit failure| F
        F --> G{ManagementError?}
        G -->|Yes| H[Print error to stderr and return one]
        G -->|No| I[Propagate exception]
    ```
    """
    args = build_parser().parse_args()
    try:
        with Session(engine) as session, session.begin():
            match args.section:
                case "role":
                    messages = manage_role(session, args)
                case "user":
                    messages = manage_user(session, args)
                case "family":
                    messages = manage_family(session, args)
                case _:
                    raise OperationNotAllowedError(f"Unknown section: {args.section}")
    except ManagementError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1
    for message in messages:
        print(message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
