"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    MONGO_URI = os.environ["MONGO_URI"]
    MONGO_DB_NAME = os.environ.get("MONGO_DB_NAME", "videotheque")
