"""Interactive CLI for provisioning the initial CyberSleuth AI Administrator."""

from __future__ import annotations

import getpass
import sys

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.services.auth_service import bootstrap_initial_admin, requires_initial_setup


def main() -> int:
    settings = get_settings()
    session_local = get_session_factory(settings.database_url)
    with session_local() as db:
        if not requires_initial_setup(db):
            print("Initial administrator setup is already complete.")
            return 1

        username = input("Administrator username: ").strip()
        full_name = input("Full name: ").strip()
        badge = input("Badge / Service ID (optional): ").strip() or None
        password = getpass.getpass("Password (min 10 chars, upper/lower/digit): ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Passwords do not match.", file=sys.stderr)
            return 1

        admin = bootstrap_initial_admin(
            db,
            settings,
            username=username,
            full_name=full_name,
            password=password,
            badge_number=badge,
        )
        print(f"Created initial administrator '{admin.username}' ({admin.id}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
