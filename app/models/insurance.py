from app import db
from datetime import datetime

class Insurance(db.Model):
    __tablename__ = 'insurance_policies'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    provider_name = db.Column(db.String(100), nullable=False)
    policy_number = db.Column(db.String(50), nullable=False)
    policy_type = db.Column(db.String(50))  # Accident & Illness, Accident Only, Wellness
    
    coverage_amount = db.Column(db.Float)  # Max annual coverage
    deductible = db.Column(db.Float)
    monthly_premium = db.Column(db.Float, nullable=False)
    
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date)
    renewal_date = db.Column(db.Date)
    
    coverage_details = db.Column(db.Text)
    excluded_conditions = db.Column(db.Text)
    
    contact_number = db.Column(db.String(20))
    website = db.Column(db.String(200))
    
    is_active = db.Column(db.Boolean, default=True)
    notes = db.Column(db.Text)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    pet = db.relationship('Pet', backref=db.backref('insurance_policies', cascade='all, delete-orphan'))
    owner = db.relationship('User', backref='pet_insurance')
    
    def is_expired(self):
        if self.end_date:
            return self.end_date < datetime.now().date()
        return False
    
    def __repr__(self):
        return f'<Insurance {self.provider_name}>'
