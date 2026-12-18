"""Entry point:  python run.py"""
from app import create_app

app = create_app()

if __name__ == "__main__":
    # debug=True gives auto-reload while developing. Never use it in production.
    app.run(host="127.0.0.1", port=5000, debug=app.config["ENV_NAME"] != "production")
