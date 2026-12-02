from app import db
from datetime import datetime

class Reminder(db.Model):
    __tablename__ = 'reminders'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    
    # Reminder details
    reminder_type = db.Column(db.String(50), nullable=False)  # appointment, medication, feeding, vaccination, diet, activity, custom
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    
    # Reference to related item (optional)
    related_id = db.Column(db.Integer)  # ID of appointment, medication, etc.
    
    # Timing
    reminder_date = db.Column(db.Date, nullable=False)  # Date of reminder
    reminder_time = db.Column(db.Time)  # Time of reminder (optional)
    
    # Status
    is_read = db.Column(db.Boolean, default=False)
    is_completed = db.Column(db.Boolean, default=False)
    
    # Priority
    priority = db.Column(db.String(20), default='normal')  # low, normal, high, urgent
    
    # Additional info
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = db.relationship('User', backref=db.backref('reminders', lazy=True, cascade='all, delete-orphan'))
    pet = db.relationship('Pet', backref=db.backref('reminders', lazy=True, cascade='all, delete-orphan'))
    
    def __repr__(self):
        return f'<Reminder {self.title} for user {self.user_id}>'
    
    @property
    def is_overdue(self):
        """Check if reminder is overdue"""
        from datetime import datetime as dt
        today = dt.utcnow().date()
        return self.reminder_date < today and not self.is_completed
    
    @property
    def is_today(self):
        """Check if reminder is for today"""
        from datetime import datetime as dt
        today = dt.utcnow().date()
        return self.reminder_date == today
    
    @property
    def is_upcoming(self):
        """Check if reminder is upcoming (within 7 days)"""
        from datetime import datetime as dt, timedelta
        today = dt.utcnow().date()
        return today < self.reminder_date <= today + timedelta(days=7)
    
    @property
    def get_emoji(self):
        """Get emoji for reminder type"""
        emoji_map = {
            'appointment': '📅',
            'medication': '💊',
            'feeding': '🍽️',
            'vaccination': '💉',
            'diet': '🥗',
            'activity': '🏃',
            'grooming': '🛁',
            'custom': '📌',
        }
        return emoji_map.get(self.reminder_type, '🔔')
