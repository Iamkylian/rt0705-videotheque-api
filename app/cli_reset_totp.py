"""CLI: clear TOTP enrollment for an admin (break-glass recovery).

Usage inside the API container:

    python -m app.cli_reset_totp --email admin@example.test
"""

from __future__ import annotations

import argparse
import os
import sys

from dotenv import load_dotenv
from pymongo import MongoClient

from app.db import ensure_indexes
from app.security import utc_now


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Reset TOTP for a user by email")
    parser.add_argument("--email", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = parse_args(argv)

    email = args.email.strip().lower()
    if "@" not in email:
        print("error: email looks invalid", file=sys.stderr)
        return 2

    mongo_uri = os.environ.get("MONGO_URI")
    db_name = os.environ.get("MONGO_DB_NAME", "videotheque")
    if not mongo_uri:
        print("error: MONGO_URI is not set", file=sys.stderr)
        return 2

    client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
    db = client[db_name]
    ensure_indexes(db)

    user = db.utilisateurs.find_one({"email": email})
    if user is None:
        print(f"error: no user for email {email}", file=sys.stderr)
        return 1

    db.utilisateurs.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "totp_actif": False,
                "modifie_le": utc_now(),
            },
            "$unset": {
                "totp_secret_enc": "",
                "totp_pending_secret_enc": "",
                "totp_last_window": "",
            },
        },
    )
    db.mfa_challenges.delete_many({"utilisateur_id": user["_id"]})
    print(f"totp reset for email={email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
