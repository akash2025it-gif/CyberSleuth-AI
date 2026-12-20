"""Provision an isolated Investigating Officer judge demo account without hardcoded secrets.

Usage (from backend/ directory with DATABASE_URL set):
    $env:JUDGE_DEMO_PASSWORD = "<strong-password>"
    .\\.venv\\Scripts\\python.exe ..\\scripts\\provision_judge_account.py --username judge_1 --full-name "Hackathon Judge 1" --seed-sample-case
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.rbac import UserRole  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.session import get_session_factory  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.audit_service import append_audit_log  # noqa: E402
from app.services.sample_scenario_service import create_or_get_sample_upi_fraud_case  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision an isolated IO judge account.")
    parser.add_argument("--username", required=True, help="Judge username (IO role only)")
    parser.add_argument("--full-name", default="Hackathon Evaluator", help="Display name")
    parser.add_argument("--badge-number", default="JUDGE-EVAL", help="Identifier label")
    parser.add_argument(
        "--seed-sample-case",
        action="store_true",
        help="Preload isolated synthetic FIR-UPI-2026-DEMO case for this judge.",
    )
    args = parser.parse_args()

    password = os.environ.get("JUDGE_DEMO_PASSWORD", "").strip()
    if not password:
        password = getpass.getpass("Enter password for judge IO account (min 10 chars): ").strip()
    if len(password) < 10:
        print("ERROR: Password must be at least 10 characters.", file=sys.stderr)
        return 1

    settings = get_settings()
    if not settings.database_url:
        print("ERROR: DATABASE_URL is not configured.", file=sys.stderr)
        return 1

    factory = get_session_factory(settings.database_url)
    with factory() as db:
        existing = db.execute(
            select(User).where(User.username == args.username.strip())
        ).scalar_one_or_none()
        if existing is not None:
            if existing.role != UserRole.INVESTIGATING_OFFICER.value:
                print(
                    f"ERROR: Account '{args.username}' already exists with non-IO role '{existing.role}'.",
                    file=sys.stderr,
                )
                return 1
            judge_user = existing
            print(f"Existing judge IO account reused: {judge_user.username}")
        else:
            judge_user = User(
                username=args.username.strip(),
                full_name=args.full_name.strip(),
                badge_number=args.badge_number.strip(),
                rank_title="Evaluator (IO Sandbox)",
                role=UserRole.INVESTIGATING_OFFICER.value,
                password_hash=hash_password(password, rounds=settings.bcrypt_rounds),
                is_active=True,
            )
            db.add(judge_user)
            db.flush()
            append_audit_log(
                db,
                actor_id=judge_user.id,
                actor_username=judge_user.username,
                actor_role=judge_user.role,
                action="JUDGE_DEMO_ACCOUNT_PROVISIONED",
                resource_type="user",
                resource_id=str(judge_user.id),
                details={"synthetic_demo_only": True, "role": judge_user.role},
            )
            db.commit()
            db.refresh(judge_user)
            print(f"Created isolated judge IO account: {judge_user.username}")

        if args.seed_sample_case:
            sample = create_or_get_sample_upi_fraud_case(
                db,
                officer=judge_user,
                settings=settings,
            )
            print(f"Sample case ready: {sample.crime_number} ({sample.id})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
