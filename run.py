from app import create_app
from app.extensions import db
from app.models import User
from app.services.schema_sync import sync_missing_columns
from app.services.seed_service import seed_all_demo_data

app = create_app()

# Ensure tables, missing columns, and default demo accounts exist even when Gunicorn starts `run:app` directly.
with app.app_context():
    db.create_all()
    sync_missing_columns()
    if not User.query.filter_by(email="admin@skillgap.demo").first():
        seed_all_demo_data(fetch_live=False)

if __name__ == "__main__":
    with app.app_context():
        seed_all_demo_data(fetch_live=True)
    app.run(host="0.0.0.0", port=5000, debug=True)
