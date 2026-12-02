from app import db
from datetime import datetime

class PetEvent(db.Model):
    __tablename__ = 'pet_events'
    
    id = db.Column(db.Integer, primary_key=True)
    
    event_name = db.Column(db.String(200), nullable=False)
    event_type = db.Column(db.String(50), nullable=False)  # Dog Show, Pet Festival, Training Class, Playdate, Competition, Adoption Drive
    
    description = db.Column(db.Text)
    
    date = db.Column(db.DateTime, nullable=False)
    end_date = db.Column(db.DateTime)
    
    location = db.Column(db.String(300), nullable=False)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    
    address = db.Column(db.String(300))
    city = db.Column(db.String(100))
    state = db.Column(db.String(50))
    zip_code = db.Column(db.String(20))
    
    organizer_name = db.Column(db.String(100))
    organizer_contact = db.Column(db.String(100))
    organizer_website = db.Column(db.String(200))
    
    entry_fee = db.Column(db.Float)
    capacity = db.Column(db.Integer)
    registered_count = db.Column(db.Integer, default=0)
    
    breed_specific = db.Column(db.String(100))  # If applicable
    age_requirement = db.Column(db.String(100))
    
    image_url = db.Column(db.String(300))
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def days_until_event(self):
        delta = self.date.date() - datetime.now().date()
        return delta.days
    
    def __repr__(self):
        return f'<PetEvent {self.event_name}>'
