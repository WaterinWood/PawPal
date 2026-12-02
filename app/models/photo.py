from app import db
from datetime import datetime

class PetPhoto(db.Model):
    __tablename__ = 'pet_photos'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    
    photo_name = db.Column(db.String(200), nullable=False)
    file_name = db.Column(db.String(200), nullable=False)
    file_path = db.Column(db.String(300), nullable=False)
    
    photo_date = db.Column(db.Date, nullable=False)
    caption = db.Column(db.Text)
    location = db.Column(db.String(200))
    
    is_milestone = db.Column(db.Boolean, default=False)
    milestone_name = db.Column(db.String(100))  # e.g., "First Day Home", "1st Birthday", "Graduation"
    
    is_favorite = db.Column(db.Boolean, default=False)
    tags = db.Column(db.String(500))  # Comma-separated tags
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    pet = db.relationship('Pet', backref=db.backref('photo_timeline', cascade='all, delete-orphan'))
    
    def __repr__(self):
        return f'<PetPhoto {self.photo_name}>'
