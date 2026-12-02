from app import db
from datetime import datetime

class ExerciseGoal(db.Model):
    __tablename__ = 'exercise_goals'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    
    goal_name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    
    target_activity_type = db.Column(db.String(50))  # Walk, Run, Play, Swim, etc.
    target_duration_minutes = db.Column(db.Integer)  # Minutes per day
    target_frequency = db.Column(db.String(50))  # Daily, 3x per week, etc.
    target_distance_km = db.Column(db.Float)  # Optional
    
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date)
    
    current_progress = db.Column(db.Float, default=0)  # Progress percentage
    is_completed = db.Column(db.Boolean, default=False)
    
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    pet = db.relationship('Pet', backref=db.backref('exercise_goals', cascade='all, delete-orphan'))
    
    def __repr__(self):
        return f'<ExerciseGoal {self.goal_name}>'
