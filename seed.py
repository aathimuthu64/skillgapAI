import os
from app import create_app
from app.extensions import db
from app.services.schema_sync import sync_missing_columns
from app.services.seed_service import seed_all_demo_data

app = create_app()

if __name__ == "__main__":
    fetch_live = os.environ.get("SEED_FETCH_LIVE", "1" if not os.environ.get("RENDER") else "0") == "1"
    with app.app_context():
        db.create_all()
        sync_missing_columns()
        result = seed_all_demo_data(fetch_live=fetch_live)
        print(result["message"])
