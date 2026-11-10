"""CLI: provision the first admin account (not exposed via public API).

Usage inside the API container:

    python -m app.cli_create_admin \\
      --email admin@example.test \\
      --nom-affiche Admin \\
      --password 'motdepasse12+'
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

from app.db import ensure_indexes
from app.security import hash_password


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create the initial admin user")
    parser.add_argument("--email", required=True)
    parser.add_argument("--nom-affiche", required=True)
    parser.add_argument("--password", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = parse_args(argv)

    email = args.email.strip().lower()
    nom = args.nom_affiche.strip()
    password = args.password

    if len(nom) < 1 or len(nom) > 80:
        print("error: nom_affiche must be 1..80 characters", file=sys.stderr)
        return 2
    if len(password) < 12:
        print("error: password must be at least 12 characters", file=sys.stderr)
        return 2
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

    now = datetime.now(timezone.utc)
    doc = {
        "email": email,
        "nom_affiche": nom,
        "role": "admin",
        "password_hash": hash_password(password),
        "actif": True,
        "cree_le": now,
        "modifie_le": now,
    }
    try:
        result = db.utilisateurs.insert_one(doc)
    except DuplicateKeyError:
        print(f"error: user already exists for email {email}", file=sys.stderr)
        return 1

    print(f"admin created id={result.inserted_id} email={email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
