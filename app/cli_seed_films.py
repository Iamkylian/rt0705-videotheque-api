"""CLI: seed the films collection from a JSON sample file.

Usage inside the API container:

    python -m app.cli_seed_films
    python -m app.cli_seed_films --file data/films.sample.json --replace
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient

from app.db import ensure_indexes
from app.validation import validate_film_create


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed films from JSON sample data")
    parser.add_argument(
        "--file",
        default="data/films.sample.json",
        help="Path to JSON array of FilmCreate-like objects",
    )
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Delete existing films (and their suivis) before seeding",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = parse_args(argv)

    mongo_uri = os.environ.get("MONGO_URI")
    db_name = os.environ.get("MONGO_DB_NAME", "videotheque")
    if not mongo_uri:
        print("error: MONGO_URI is not set", file=sys.stderr)
        return 2

    path = Path(args.file)
    if not path.is_file():
        # Allow running from /app in the container with repo data mounted or copied.
        alt = Path("/app") / args.file
        path = alt if alt.is_file() else path
    if not path.is_file():
        print(f"error: file not found: {args.file}", file=sys.stderr)
        return 2

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        print("error: JSON root must be an array", file=sys.stderr)
        return 2

    client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
    db = client[db_name]
    ensure_indexes(db)

    if args.replace:
        film_ids = [f["_id"] for f in db.films.find({}, {"_id": 1})]
        db.films.delete_many({})
        if film_ids:
            db.suivis.delete_many({"film_id": {"$in": film_ids}})
        print(f"cleared {len(film_ids)} existing films and related suivis")

    inserted = 0
    skipped = 0
    for index, raw in enumerate(payload):
        doc, details = validate_film_create(raw)
        if details:
            print(f"skip[{index}] validation: {details}", file=sys.stderr)
            skipped += 1
            continue
        assert doc is not None
        # Avoid exact titre+annee duplicates on re-run without --replace
        existing = db.films.find_one({"titre": doc["titre"], "annee": doc["annee"]})
        if existing is not None and not args.replace:
            print(f"skip[{index}] already exists: {doc['titre']} ({doc['annee']})")
            skipped += 1
            continue
        db.films.insert_one(doc)
        inserted += 1
        print(f"inserted: {doc['titre']} ({doc['annee']})")

    print(f"done: inserted={inserted} skipped={skipped}")
    return 0 if inserted or skipped else 1


if __name__ == "__main__":
    raise SystemExit(main())
