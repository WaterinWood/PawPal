from app import db
from datetime import datetime

class HealthRecord(db.Model):
    __tablename__ = 'health_records'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    record_type = db.Column(db.String(50), nullable=False)  # Vaccination, Checkup, Surgery, etc.
    description = db.Column(db.Text)
    date = db.Column(db.DateTime, default=datetime.utcnow)
    veterinarian = db.Column(db.String(100))
    clinic_name = db.Column(db.String(100))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<HealthRecord {self.record_type} for pet {self.pet_id}>'
