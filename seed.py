import os
from sqlalchemy import inspect, text
from app import create_app
from app.extensions import db
from app.services.seed_service import seed_all_demo_data


def sync_missing_columns():
    """Safely add newly introduced columns on existing persistent databases (e.g. Render Postgres/SQLite)."""
    inspector = inspect(db.engine)
    dialect = db.engine.dialect.name
    bool_false = "FALSE" if dialect == "postgresql" else "0"

    if inspector.has_table("user_profiles"):
        cols = {c["name"] for c in inspector.get_columns("user_profiles")}
        statements = []
        if "gender" not in cols:
            statements.append("ALTER TABLE user_profiles ADD COLUMN gender VARCHAR(20)")
        if "has_ncl_certificate" not in cols:
            statements.append(
                f"ALTER TABLE user_profiles ADD COLUMN has_ncl_certificate BOOLEAN NOT NULL DEFAULT {bool_false}"
            )
        for stmt in statements:
            db.session.execute(text(stmt))
        if statements:
            db.session.commit()


app = create_app()

if __name__ == "__main__":
    fetch_live = os.environ.get("SEED_FETCH_LIVE", "1" if not os.environ.get("RENDER") else "0") == "1"
    with app.app_context():
        db.create_all()
        sync_missing_columns()
        result = seed_all_demo_data(fetch_live=fetch_live)
        print(result["message"])
