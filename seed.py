"""Add sample categories and products:  python seed.py

Safe to run many times: existing rows are skipped, not duplicated.
(The app also seeds itself automatically on first start.)
"""
from app import create_app
from app.seed_data import seed_database

if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        added = seed_database()
        print(f"Seed complete. New products added: {added}")
