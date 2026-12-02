from app import db
from datetime import datetime

class TelemedicineConsultation(db.Model):
    __tablename__ = 'telemedicine_consultations'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    veterinarian_name = db.Column(db.String(100), nullable=False)
    clinic_name = db.Column(db.String(100))
    license_number = db.Column(db.String(50))
    
    consultation_type = db.Column(db.String(50), nullable=False)  # Follow-up, Initial, Emergency, Second Opinion
    
    scheduled_date = db.Column(db.DateTime, nullable=False)
    completed_date = db.Column(db.DateTime)
    duration_minutes = db.Column(db.Integer)
    
    reason = db.Column(db.Text, nullable=False)
    symptoms = db.Column(db.Text)
    medical_history = db.Column(db.Text)
    
    consultation_link = db.Column(db.String(300))  # Video call link
    meeting_platform = db.Column(db.String(50))  # Zoom, Teams, etc.
    
    diagnosis = db.Column(db.Text)
    treatment_plan = db.Column(db.Text)
    prescribed_medication = db.Column(db.Text)
    follow_up_needed = db.Column(db.Boolean, default=False)
    follow_up_date = db.Column(db.DateTime)
    
    cost = db.Column(db.Float)
    payment_status = db.Column(db.String(20), default='pending')  # Pending, Paid, Insurance Claim
    
    status = db.Column(db.String(20), default='scheduled')  # Scheduled, Completed, Cancelled
    cancellation_reason = db.Column(db.Text)
    
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    pet = db.relationship('Pet', backref=db.backref('telemedicine_consultations', cascade='all, delete-orphan'))
    owner = db.relationship('User', backref='vet_consultations')
    
    def __repr__(self):
        return f'<TelemedicineConsultation {self.veterinarian_name}>'
