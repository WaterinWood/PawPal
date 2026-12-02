from app import db
from datetime import datetime

class Grooming(db.Model):
    __tablename__ = 'grooming_records'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    grooming_type = db.Column(db.String(50), nullable=False)  # Bath, Haircut, Nail Trim, Ear Clean, Teeth Cleaning, Full Grooming
    service_provider = db.Column(db.String(100))
    location = db.Column(db.String(200))
    
    scheduled_date = db.Column(db.Date, nullable=False)
    scheduled_time = db.Column(db.Time)
    completed_date = db.Column(db.Date)
    
    cost = db.Column(db.Float)
    status = db.Column(db.String(20), default='scheduled')  # Scheduled, Completed, Cancelled
    
    notes_before = db.Column(db.Text)
    notes_after = db.Column(db.Text)
    
    pet_behavior = db.Column(db.String(100))  # Cooperative, Anxious, Aggressive, Calm
    special_requests = db.Column(db.Text)
    
    phone_number = db.Column(db.String(20))
    address = db.Column(db.String(300))
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    pet = db.relationship('Pet', backref=db.backref('grooming_records', cascade='all, delete-orphan'))
    owner = db.relationship('User', backref='grooming_bookings')
    
    def __repr__(self):
        return f'<Grooming {self.grooming_type}>'
