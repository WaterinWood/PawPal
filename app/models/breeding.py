from app import db
from datetime import datetime

class BreedingRecord(db.Model):
    __tablename__ = 'breeding_records'
    
    id = db.Column(db.Integer, primary_key=True)
    breeder_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    sire_pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'))  # Male parent
    dame_pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'))  # Female parent
    
    sire_name = db.Column(db.String(100))
    dame_name = db.Column(db.String(100))
    
    breed_date = db.Column(db.Date)
    expected_delivery_date = db.Column(db.Date)
    actual_delivery_date = db.Column(db.Date)
    
    litter_size = db.Column(db.Integer)
    males = db.Column(db.Integer)
    females = db.Column(db.Integer)
    
    complications = db.Column(db.Text)
    
    # Offspring tracking
    offspring_details = db.Column(db.JSON)  # Store puppy/kitten details
    
    health_clearances = db.Column(db.Text)  # Health tests done
    genetic_testing = db.Column(db.Text)
    
    breeding_purpose = db.Column(db.String(100))  # Show, Pet Quality, Working, Breeding Stock
    
    pedigree = db.Column(db.Text)
    
    registration_number = db.Column(db.String(50))
    registry = db.Column(db.String(100))  # AKC, CKC, etc.
    
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    breeder = db.relationship('User', backref='breeding_records')
    sire = db.relationship('Pet', foreign_keys=[sire_pet_id], backref='sire_breedings')
    dame = db.relationship('Pet', foreign_keys=[dame_pet_id], backref='dame_breedings')
    
    def __repr__(self):
        return f'<BreedingRecord {self.sire_name} x {self.dame_name}>'
