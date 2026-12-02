from app import db
from datetime import datetime

class Medication(db.Model):
    __tablename__ = 'medications'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    dosage = db.Column(db.String(100), nullable=False)
    frequency = db.Column(db.String(100), nullable=False)  # e.g., "Once daily", "Twice daily"
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date)
    reason = db.Column(db.String(200))
    prescribed_by = db.Column(db.String(100))
    side_effects = db.Column(db.Text)
    notes = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Refill tracking: doses on hand as of `supply_counted_on`
    supply_doses = db.Column(db.Float)
    supply_counted_on = db.Column(db.Date)
    stopped_on = db.Column(db.Date)     # set when the owner taps "Stop"; the planned end_date is kept
    
    def __repr__(self):
        return f'<Medication {self.name} for pet {self.pet_id}>'


class FeedingSchedule(db.Model):
    __tablename__ = 'feeding_schedules'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    food_name = db.Column(db.String(100), nullable=False)
    food_type = db.Column(db.String(50))  # Dry, Wet, Raw, etc.
    amount = db.Column(db.String(50), nullable=False)  # e.g., "200g"
    frequency = db.Column(db.String(100), nullable=False)  # e.g., "Twice daily"
    time_1 = db.Column(db.String(10))  # HH:MM format
    time_2 = db.Column(db.String(10))
    time_3 = db.Column(db.String(10))
    dietary_restrictions = db.Column(db.Text)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<FeedingSchedule for pet {self.pet_id}>'
