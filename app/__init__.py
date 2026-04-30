from flask import Flask
from flask_cors import CORS
from sqlalchemy import inspect, text

from app.config import Config
from app.extensions import Base, db_session, init_db
from app.routes.games import games_bp
from app.routes.health import health_bp
from app.routes.users import auth_bp, users_bp
from app.routes.visits import visits_bp

# to delete if I migrate the whole database


def ensure_profile_columns(engine):
    inspector = inspect(engine)
    user_columns = {column["name"]
                    for column in inspector.get_columns("users")}
    profile_columns = {
        "biography": "TEXT",
        "avatar_blob": "BLOB",
        "avatar_mime_type": "VARCHAR(100)",
        "avatar_updated_at": "DATETIME",
    }

    missing_columns = {
        column_name: column_type
        for column_name, column_type in profile_columns.items()
        if column_name not in user_columns
    }
    if not missing_columns:
        return

    with engine.begin() as connection:
        for column_name, column_type in missing_columns.items():
            connection.execute(
                text(
                    f"ALTER TABLE users ADD COLUMN {column_name} {column_type}")
            )


def create_app(config_class: type[Config] = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    engine = init_db(app.config["SQLALCHEMY_DATABASE_URI"])
    CORS(
        app,
        origins=app.config["CORS_ORIGINS"],
        supports_credentials=True,
    )

    app.register_blueprint(health_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(games_bp)
    app.register_blueprint(visits_bp)

    @app.teardown_appcontext
    def shutdown_session(exception=None):
        db_session.remove()

    Base.metadata.create_all(bind=engine)
    ensure_profile_columns(engine)

    return app
