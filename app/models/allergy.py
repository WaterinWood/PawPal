from app import db
from datetime import datetime

class Allergy(db.Model):
    __tablename__ = 'allergies'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    
    allergen_name = db.Column(db.String(100), nullable=False)  # e.g., "Chicken", "Wheat", "Penicillin"
    allergen_type = db.Column(db.String(50), nullable=False)  # Food, Medication, Environmental, Other
    severity = db.Column(db.String(20), default='mild')  # Mild, Moderate, Severe
    
    symptoms = db.Column(db.Text)  # Itching, vomiting, rash, swelling, etc.
    reaction_date = db.Column(db.Date)
    
    treatment = db.Column(db.Text)
    avoid_products = db.Column(db.Text)  # Products/brands to avoid
    
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    pet = db.relationship('Pet', backref=db.backref('allergies', cascade='all, delete-orphan'))
    
    def __repr__(self):
        return f'<Allergy {self.allergen_name}>'
