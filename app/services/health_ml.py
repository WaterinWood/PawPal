"""
Simple ML prototype for pet health risk prediction.

This module builds a small dataset from existing DB records (counts and keyword features),
trains a logistic regression classifier, and saves/loads the model for prediction.

Note: functions that access the database must be run inside a Flask application context.
"""

from datetime import datetime, timedelta
import os
import random
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from joblib import dump, load

from app import db
from app.models.pet import Pet
from app.models.health import HealthRecord
from app.models.health_insight import HealthInsight
from app.models.activity import PetActivity

MODEL_PATH_DEFAULT = os.path.join('instance', 'health_model.joblib')


def _pet_features(pet):
    """Compute a small feature vector for a pet from DB records."""
    now = datetime.now()

    # Total health records
    record_count = HealthRecord.query.filter_by(pet_id=pet.id).count()

    # Recent activity count (last 7 days)
    seven_days_ago = now - timedelta(days=7)
    recent_activity_count = PetActivity.query.filter_by(pet_id=pet.id).filter(
        PetActivity.activity_date >= seven_days_ago.date()
    ).count()

    # Concerning keyword count in recent health notes (last 90 days)
    ninety_days_ago = now - timedelta(days=90)
    recent_records = HealthRecord.query.filter_by(pet_id=pet.id).filter(
        HealthRecord.date >= ninety_days_ago
    ).all()
    concerning_keywords = ['pain', 'vomit', 'diarrhea', 'lethargy', 'cough', 'seizure', 'limping']
    concerning_count = 0
    for r in recent_records:
        if r.notes:
            txt = r.notes.lower()
            for k in concerning_keywords:
                if k in txt:
                    concerning_count += 1

    # Recent alerts (label proxy): whether HealthInsight with warning/critical exists in last 90 days
    recent_insights = HealthInsight.query.filter_by(pet_id=pet.id).filter(
        HealthInsight.created_at >= ninety_days_ago
    ).all()
    recent_alerts = sum(1 for i in recent_insights if i.severity in ('warning', 'critical'))

    # Age
    age = pet.age or 0

    return [record_count, recent_activity_count, concerning_count, recent_alerts, age]


def build_dataset():
    """Build features X and labels y from existing pets.

    Labeling heuristic: y=1 if the pet has any `warning` or `critical` HealthInsight in
    the last 90 days, otherwise 0. This is a simple proxy for 'health risk'.
    """
    pets = Pet.query.all()
    X = []
    y = []
    now = datetime.now()
    ninety_days_ago = now - timedelta(days=90)

    for pet in pets:
        # require at least one health record to include
        if HealthRecord.query.filter_by(pet_id=pet.id).count() == 0:
            continue

        features = _pet_features(pet)

        # Label: has recent warning/critical insight
        insights = HealthInsight.query.filter_by(pet_id=pet.id).filter(
            HealthInsight.created_at >= ninety_days_ago
        ).all()
        label = 1 if any(i.severity in ('warning', 'critical') for i in insights) else 0

        X.append(features)
        y.append(label)

    return X, y


def build_synthetic_dataset(n_samples=50, seed=42):
    """Build a deterministic synthetic dataset for demo/training fallback.

    Features:
        [record_count, recent_activity_count, concerning_count, recent_alerts, age]
    Label heuristic:
        Higher concerning_count + recent_alerts + low activity => higher risk.
    """
    rng = random.Random(seed)
    X = []
    y = []

    for _ in range(n_samples):
        record_count = rng.randint(1, 25)
        recent_activity_count = rng.randint(0, 12)
        concerning_count = rng.randint(0, 8)
        recent_alerts = rng.randint(0, 5)
        age = rng.randint(1, 16)

        # Simple score-based synthetic labeling
        score = (1.3 * concerning_count) + (1.7 * recent_alerts) - (0.25 * recent_activity_count) + (0.05 * age)
        label = 1 if score >= 4.5 else 0

        X.append([record_count, recent_activity_count, concerning_count, recent_alerts, age])
        y.append(label)

    return X, y


def train_and_save_model(model_path=MODEL_PATH_DEFAULT, allow_synthetic_fallback=False):
    """Train a logistic regression model and save it to `model_path`.

    Returns the trained pipeline.
    """
    X, y = build_dataset()
    if len(X) < 5:
        if not allow_synthetic_fallback:
            raise RuntimeError('Not enough data to train a model; need at least 5 samples')
        X, y = build_synthetic_dataset()

    clf = Pipeline([
        ('scaler', StandardScaler()),
        ('lr', LogisticRegression(max_iter=1000))
    ])

    clf.fit(X, y)

    os.makedirs(os.path.dirname(model_path), exist_ok=True)
    dump(clf, model_path)
    return clf


def train_and_save_model_with_info(model_path=MODEL_PATH_DEFAULT, allow_synthetic_fallback=False):
    """Train and save model, returning metadata about the training source.

    Returns:
        dict: {
            'used_synthetic': bool,
            'sample_count': int,
            'model_path': str
        }
    """
    X, y = build_dataset()
    used_synthetic = False

    if len(X) < 5:
        if not allow_synthetic_fallback:
            raise RuntimeError('Not enough data to train a model; need at least 5 samples')
        X, y = build_synthetic_dataset()
        used_synthetic = True

    clf = Pipeline([
        ('scaler', StandardScaler()),
        ('lr', LogisticRegression(max_iter=1000))
    ])
    clf.fit(X, y)

    os.makedirs(os.path.dirname(model_path), exist_ok=True)
    dump(clf, model_path)

    return {
        'used_synthetic': used_synthetic,
        'sample_count': len(X),
        'model_path': model_path
    }


def load_model(model_path=MODEL_PATH_DEFAULT):
    if not os.path.exists(model_path):
        raise FileNotFoundError(f'Model not found at {model_path}')
    return load(model_path)


def predict_pet_risk(pet_id, model_path=MODEL_PATH_DEFAULT):
    """Return risk probability (0..1) for given `pet_id` using saved model."""
    pet = Pet.query.get(pet_id)
    if not pet:
        raise ValueError('Pet not found')

    model = load_model(model_path)
    features = _pet_features(pet)
    prob = model.predict_proba([features])[0][1]
    return float(prob)


def demo_train_and_predict(sample_pet_id=None):
    """Helper to train (if possible) and predict for `sample_pet_id`.

    Must be run inside Flask app context.
    """
    clf = train_and_save_model()
    result = None
    if sample_pet_id:
        result = predict_pet_risk(sample_pet_id)
    return {'trained': True, 'prediction': result}


def train_demo_model(model_path=MODEL_PATH_DEFAULT, n_samples=50, seed=42):
    """Train and save a model using synthetic data only."""
    X, y = build_synthetic_dataset(n_samples=n_samples, seed=seed)
    clf = Pipeline([
        ('scaler', StandardScaler()),
        ('lr', LogisticRegression(max_iter=1000))
    ])
    clf.fit(X, y)
    os.makedirs(os.path.dirname(model_path), exist_ok=True)
    dump(clf, model_path)
    return clf
