from app import db
from datetime import datetime

class Vaccination(db.Model):
    __tablename__ = 'vaccinations'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    
    vaccine_name = db.Column(db.String(100), nullable=False)  # e.g., "Rabies", "DHPP"
    vaccine_type = db.Column(db.String(50))  # Mandatory, Recommended
    administered_date = db.Column(db.Date, nullable=False)
    expiry_date = db.Column(db.Date)
    next_booster_date = db.Column(db.Date)
    
    veterinarian = db.Column(db.String(100))
    clinic_name = db.Column(db.String(100))
    batch_number = db.Column(db.String(50))
    notes = db.Column(db.Text)
    
    reminder_set = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    pet = db.relationship('Pet', backref=db.backref('vaccinations', cascade='all, delete-orphan'))
    
    def is_expired(self):
        if self.expiry_date:
            return self.expiry_date < datetime.now().date()
        return False
    
    def days_until_booster(self):
        if self.next_booster_date:
            delta = self.next_booster_date - datetime.now().date()
            return delta.days
        return None
    
    def __repr__(self):
        return f'<Vaccination {self.vaccine_name}>'
