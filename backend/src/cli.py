# 生成管理员密码、导入数据
import argparse
import secrets
from pathlib import Path

from src.config import Settings
from src.database import make_engine, make_session_factory
from src.services import import_csv, import_curves


def main():
    parser = argparse.ArgumentParser(description="AUDIO-UI local administration")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("import", "import-csv"):
        commands.add_parser(command).add_argument("path", type=Path)
    commands.add_parser("init-manager", help="Generate MANAGER_PASSWORD in local .env")
    args = parser.parse_args()
    if args.command == "init-manager":
        if Settings().manager_password:
            parser.exit(
                1, "Manager password already configured; existing configuration preserved.\n"
            )
        with Path(".env").open("a") as file:
            file.write(f"\nMANAGER_PASSWORD={secrets.token_urlsafe(24)}\n")
        print("Generated MANAGER_PASSWORD in .env. Keep this file private; restart the backend.")
        return
    engine = make_engine(Settings().database_url)
    try:
        with make_session_factory(engine)() as db:
            if args.command == "import":
                inserted, skipped = import_curves(db, args.path)
            else:
                inserted, skipped = import_csv(db, args.path)
    finally:
        engine.dispose()
    print(f"Imported {inserted} curves; skipped {skipped} identical existing curves.")


if __name__ == "__main__":
    main()
