#生成管理员密码、导入数据
import argparse
import secrets
from pathlib import Path

from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.database import make_engine, make_session_factory
from app.schemas import MethodPackage
from app.services import import_csv, import_curves, import_method_package


def main():
    parser = argparse.ArgumentParser(description="AUDIO-UI local administration")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("import", "import-csv", "import-method"):
        commands.add_parser(command).add_argument("path", type=Path)
    commands.add_parser("init-manager", help="Generate MANAGER_PASSWORD in local .env")
    args = parser.parse_args()
    if args.command == "init-manager":
        if Settings().manager_password:
            parser.exit(
                1, "Manager password already configured; existing configuration preserved.\n"
            )
        with Path(".env").open("a", encoding="utf-8") as file:
            file.write(f"\nMANAGER_PASSWORD={secrets.token_urlsafe(24)}\n")
        print("Generated MANAGER_PASSWORD in .env. Keep this file private; restart the backend.")
        return
    engine = make_engine(Settings().database_url)
    try:
        with make_session_factory(engine)() as db:
            if args.command == "import":
                inserted, skipped = import_curves(db, args.path)
            elif args.command == "import-csv":
                inserted, skipped = import_csv(db, args.path)
            else:
                package = MethodPackage.model_validate_json(args.path.read_text(encoding="utf-8"))
                with db.begin():
                    inserted, skipped = import_method_package(db, package)
        print(f"Imported {inserted} curves; skipped {skipped} identical existing curves.")
    except (OSError, ValueError, IntegrityError) as exc:
        parser.exit(1, f"Import failed; no changes saved: {exc}\n")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
