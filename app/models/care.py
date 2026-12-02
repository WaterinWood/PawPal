"""Models for the daily care routine and weight tracking."""
from app import db
from datetime import datetime


class CareLog(db.Model):
    """One row per completed routine task per day (e.g. 'feed-3-1' on 2026-12-01)."""
    __tablename__ = 'care_logs'

    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False, index=True)
    task_key = db.Column(db.String(60), nullable=False)
    log_date = db.Column(db.Date, nullable=False, index=True)
    done_at = db.Column(db.DateTime, default=datetime.utcnow)
    done_by = db.Column(db.String(80))  # username, or "sitter" when ticked from a sitter link

    pet = db.relationship('Pet', backref=db.backref('care_logs', lazy=True, cascade='all, delete-orphan'))

    __table_args__ = (db.UniqueConstraint('pet_id', 'task_key', 'log_date', name='uq_care_task_day'),)


class WeightLog(db.Model):
    __tablename__ = 'weight_logs'

    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False, index=True)
    weight_kg = db.Column(db.Float, nullable=False)
    logged_on = db.Column(db.Date, nullable=False)
    note = db.Column(db.String(200))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    pet = db.relationship('Pet', backref=db.backref('weight_logs', lazy=True, cascade='all, delete-orphan',
                                                    order_by='WeightLog.logged_on'))


class HealthCheckin(db.Model):
    """A 10-second daily check: appetite, energy, stool (+ optional note).
    Scales: appetite/energy 1 = low, 2 = normal, 3 = high."""
    __tablename__ = 'health_checkins'

    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False, index=True)
    checkin_date = db.Column(db.Date, nullable=False, index=True)
    appetite = db.Column(db.Integer)        # 1 low, 2 normal, 3 hungry
    energy = db.Column(db.Integer)          # 1 low, 2 normal, 3 bouncy
    stool = db.Column(db.String(12))        # normal, soft, diarrhoea, none, hard
    vomited = db.Column(db.Boolean, default=False)
    note = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    pet = db.relationship('Pet', backref=db.backref('checkins', lazy=True, cascade='all, delete-orphan'))

    __table_args__ = (db.UniqueConstraint('pet_id', 'checkin_date', name='uq_checkin_day'),)


class VetQuestion(db.Model):
    """Questions the owner wants to remember to ask at the next vet visit."""
    __tablename__ = 'vet_questions'

    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False, index=True)
    text = db.Column(db.String(300), nullable=False)
    answer = db.Column(db.String(500))
    is_done = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    pet = db.relationship('Pet', backref=db.backref('vet_questions', lazy=True, cascade='all, delete-orphan'))


class AssistantMessage(db.Model):
    """Ask PawPal conversation history (per pet, per user)."""
    __tablename__ = 'assistant_messages'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), index=True)
    role = db.Column(db.String(10), nullable=False)   # user / assistant
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    pet = db.relationship('Pet', backref=db.backref('assistant_messages', lazy=True, cascade='all, delete-orphan'))


class AIUsage(db.Model):
    """One row per AI request (chat or photo scan), for per-user and global daily limits."""
    __tablename__ = 'ai_usage'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    kind = db.Column(db.String(10), nullable=False)          # chat / scan
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)


class LoginFailure(db.Model):
    """Failed login attempts, shared by all server workers (see app/security.py)."""
    __tablename__ = 'login_failures'

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(200), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)


class AlertOutcome(db.Model):
    """What actually happened after an alert: the owner's answer to "What happened?".

    This is PawPal's ground truth. Without it nobody can tell whether alerts help or just
    add noise. One row per pet, signal and episode (`since` = the first unusual day)."""
    __tablename__ = 'alert_outcomes'

    OUTCOMES = ('vet_problem', 'vet_clear', 'resolved', 'mistap', 'watching')

    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False, index=True)
    source = db.Column(db.String(10), nullable=False)       # 'normal' (pet's own baseline) or 'rule'
    signal = db.Column(db.String(20), nullable=False)       # appetite, energy, stool, vomit, weight, ...
    since = db.Column(db.Date, nullable=False)              # first unusual day of this episode
    outcome = db.Column(db.String(12), nullable=False)
    note = db.Column(db.String(200))
    species = db.Column(db.String(30))                      # copied for reporting
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    pet = db.relationship('Pet', backref=db.backref('alert_outcomes', lazy=True, cascade='all, delete-orphan'))

    __table_args__ = (db.UniqueConstraint('pet_id', 'source', 'signal', 'since', name='uq_alert_outcome'),)
