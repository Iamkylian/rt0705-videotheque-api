"""Flask application factory for the RT0705 videotheque API."""

from __future__ import annotations

import os

from flask import Flask, jsonify
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.config import Config
from app.db import ensure_indexes
from app.routes.admin import bp as admin_bp
from app.routes.admin_users import bp as admin_users_bp
from app.routes.auth import bp as auth_bp
from app.routes.docs import bp as docs_bp
from app.routes.films import bp as films_bp
from app.routes.moi import bp as moi_bp
from app.routes.tmdb import bp as tmdb_bp


def create_app(config: type[Config] | None = None) -> Flask:
    app = Flask(__name__)
    app.url_map.strict_slashes = False
    app.config.from_object(config or Config)

    client = MongoClient(
        app.config["MONGO_URI"],
        serverSelectionTimeoutMS=2000,
    )
    app.extensions["mongo_client"] = client
    app.extensions["db"] = client[app.config["MONGO_DB_NAME"]]

    ensure_indexes(app.extensions["db"])
    app.register_blueprint(auth_bp)
    app.register_blueprint(films_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(admin_users_bp)
    app.register_blueprint(moi_bp)
    app.register_blueprint(tmdb_bp)
    app.register_blueprint(docs_bp)

    @app.get("/health")
    def health():
        mongo_status = "up"
        http_status = 200
        try:
            client.admin.command("ping")
        except PyMongoError:
            mongo_status = "down"
            http_status = 503

        body = {
            "status": "ok" if http_status == 200 else "degraded",
            "service": "rt0705-videotheque-api",
            "mongodb": mongo_status,
            "version": os.environ.get("GIT_SHA", "dev"),
        }
        return jsonify(body), http_status

    @app.get("/api/v1")
    def api_root():
        return jsonify(
            {
                "name": "RT0705 Videotheque API",
                "version": "v1",
                "status": "api-core-ready",
            }
        )

    return app
