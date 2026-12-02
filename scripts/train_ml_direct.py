"""Standalone trainer that initializes the DB without importing `create_app()`.

This avoids importing application factory (and Babel registration) while
still allowing us to run `train_and_save_model()` inside an app context.

Run with the project's Python (pyenv):
  python3 scripts/train_ml_direct.py
"""
from flask import Flask
import os
import sys

# Ensure project root is on sys.path so `import app` works when run from scripts/
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Import the shared SQLAlchemy instance
from app import db

def make_app():
    app = Flask(__name__)
    app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///petcare.db')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    return app

def main():
    app = make_app()
    db.init_app(app)

    with app.app_context():
        # Import and run training inside app context
        from app.services.health_ml import train_and_save_model
        try:
            train_and_save_model(allow_synthetic_fallback=True)
            print('Model trained and saved successfully (real-data or synthetic fallback).')
        except Exception as e:
            print('Error training model:', e)

if __name__ == '__main__':
    main()
