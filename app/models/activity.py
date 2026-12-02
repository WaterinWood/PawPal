from app import db
from datetime import datetime

class PetActivity(db.Model):
    __tablename__ = 'pet_activities'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    
    # Activity Information
    activity_type = db.Column(db.String(50), nullable=False)  # Walk, Play, Exercise, Sleep, Eating, Training, Grooming, Vet Visit, etc.
    title = db.Column(db.String(200), nullable=False)  # e.g., "Morning walk in the park"
    
    # Time Information
    activity_date = db.Column(db.Date, nullable=False)  # Date of activity
    start_time = db.Column(db.Time)  # Time activity started (optional)
    duration_minutes = db.Column(db.Integer)  # Duration in minutes (optional)
    
    # Activity Details
    location = db.Column(db.String(200))  # Where the activity happened (optional)
    mood = db.Column(db.String(50))  # Pet's mood during activity: Happy, Energetic, Calm, Sleepy, Playful, Lazy, Anxious
    intensity = db.Column(db.String(50))  # Activity intensity: Light, Moderate, Vigorous
    distance_km = db.Column(db.Float)  # Distance covered (for walks/runs)
    
    # Health observations during activity
    energy_level = db.Column(db.Integer)  # 1-10 scale
    appetite_level = db.Column(db.Integer)  # 1-10 scale (if eating activity)
    behavior_notes = db.Column(db.Text)  # Any behavioral observations
    
    # Additional information
    tags = db.Column(db.String(500))  # Comma-separated tags (e.g., "park,sunny,with-friends")
    notes = db.Column(db.Text)  # General notes
    
    # Record metadata
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationship
    pet = db.relationship('Pet', backref=db.backref('activities', lazy=True, cascade='all, delete-orphan'))
    
    def __repr__(self):
        return f'<PetActivity {self.activity_type} for pet {self.pet_id}>'
    
    @property
    def get_emoji(self):
        """Get emoji for activity type"""
        emoji_map = {
            'Walk': '🚶',
            'Play': '🎾',
            'Exercise': '🏃',
            'Running': '🏃',
            'Swimming': '🏊',
            'Training': '🎓',
            'Sleep': '😴',
            'Eating': '🍽️',
            'Grooming': '🛁',
            'Vet Visit': '🏥',
            'Socializing': '👥',
            'Fetch': '🎾',
            'Nap': '😴',
            'Rest': '🛋️',
        }
        return emoji_map.get(self.activity_type, '🐾')


class ActivityGoal(db.Model):
    __tablename__ = 'activity_goals'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    
    # Goal Information
    goal_type = db.Column(db.String(50), nullable=False)  # Daily walk time, weekly exercise, etc.
    target_value = db.Column(db.Float, nullable=False)  # Target (e.g., 60 for 60 minutes)
    unit = db.Column(db.String(50), nullable=False)  # minutes, km, times per week, etc.
    
    # Goal tracking
    current_progress = db.Column(db.Float, default=0)
    is_active = db.Column(db.Boolean, default=True)
    start_date = db.Column(db.Date, default=datetime.utcnow)
    end_date = db.Column(db.Date)  # Optional end date
    
    # Notes
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationship
    pet = db.relationship('Pet', backref=db.backref('activity_goals', lazy=True, cascade='all, delete-orphan'))
    
    def __repr__(self):
        return f'<ActivityGoal {self.goal_type} for pet {self.pet_id}>'
    
    @property
    def progress_percentage(self):
        """Calculate progress percentage"""
        if self.target_value == 0:
            return 0
        return min(int((self.current_progress / self.target_value) * 100), 100)
