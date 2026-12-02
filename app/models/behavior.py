from app import db
from datetime import datetime

class BehaviorRecord(db.Model):
    __tablename__ = 'behavior_records'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    
    behavior_type = db.Column(db.String(100), nullable=False)  # Aggression, Anxiety, Destructive, Excessive Barking, etc.
    severity = db.Column(db.String(20), default='mild')  # Mild, Moderate, Severe
    
    description = db.Column(db.Text, nullable=False)
    triggers = db.Column(db.Text)  # What causes the behavior
    context = db.Column(db.Text)  # When/where it happens
    
    frequency = db.Column(db.String(50))  # How often
    duration = db.Column(db.String(100))  # How long each episode lasts
    
    observed_date = db.Column(db.Date, nullable=False)
    
    intervention = db.Column(db.Text)  # How was it handled
    response = db.Column(db.Text)  # How did pet respond
    
    consulting_trainer = db.Column(db.Boolean, default=False)
    trainer_notes = db.Column(db.Text)
    
    trend = db.Column(db.String(20))  # Improving, Worsening, Stable
    
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    pet = db.relationship('Pet', backref=db.backref('behavior_records', cascade='all, delete-orphan'))
    
    def __repr__(self):
        return f'<BehaviorRecord {self.behavior_type}>'
