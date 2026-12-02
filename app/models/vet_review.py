from app import db
from datetime import datetime

class VetReview(db.Model):
    __tablename__ = 'vet_reviews'
    
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    clinic_name = db.Column(db.String(100), nullable=False)
    veterinarian_name = db.Column(db.String(100), nullable=False)
    address = db.Column(db.String(300))
    phone = db.Column(db.String(20))
    website = db.Column(db.String(200))
    email = db.Column(db.String(100))
    
    # Review Details
    rating = db.Column(db.Integer)  # 1-5 stars
    visit_date = db.Column(db.Date)
    
    service_quality = db.Column(db.Integer)  # 1-5
    cleanliness = db.Column(db.Integer)  # 1-5
    staff_friendliness = db.Column(db.Integer)  # 1-5
    value_for_money = db.Column(db.Integer)  # 1-5
    
    review_title = db.Column(db.String(200))
    review_text = db.Column(db.Text)
    
    # Experience
    wait_time = db.Column(db.String(50))
    communication = db.Column(db.Text)
    diagnosis_accuracy = db.Column(db.String(50))  # Good, Fair, Poor
    treatment_effectiveness = db.Column(db.String(50))
    
    # Would recommend
    would_recommend = db.Column(db.Boolean, default=True)
    
    helpful_votes = db.Column(db.Integer, default=0)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    owner = db.relationship('User', backref='vet_reviews')
    
    def __repr__(self):
        return f'<VetReview {self.clinic_name}>'
