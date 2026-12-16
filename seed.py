from app import create_app
from app.extensions import db
from app.services.seed_service import seed_all_demo_data

app = create_app()

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        result = seed_all_demo_data(fetch_live=True)
        print(result["message"])
