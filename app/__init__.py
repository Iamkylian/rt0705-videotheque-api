"""Flask application factory for the RT0705 videotheque API."""

from __future__ import annotations

from flask import Flask, jsonify
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.config import Config


def create_app(config: type[Config] | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config or Config)

    client = MongoClient(
        app.config["MONGO_URI"],
        serverSelectionTimeoutMS=2000,
    )
    app.extensions["mongo_client"] = client
    app.extensions["db"] = client[app.config["MONGO_DB_NAME"]]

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
        }
        return jsonify(body), http_status

    @app.get("/api/v1")
    def api_root():
        return jsonify(
            {
                "name": "RT0705 Videotheque API",
                "version": "v1",
                "status": "bootstrap",
            }
        )

    return app
