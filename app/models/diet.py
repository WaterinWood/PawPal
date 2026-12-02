from app import db
from datetime import datetime

class DietRecord(db.Model):
    __tablename__ = 'diet_records'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    
    # Food information
    food_name = db.Column(db.String(100), nullable=False)
    food_type = db.Column(db.String(50), nullable=False)  # Dry, Wet, Raw, Homemade, etc.
    brand = db.Column(db.String(100))
    
    # Quantity and nutrition
    quantity_grams = db.Column(db.Float, nullable=False)  # grams per serving
    calories_per_serving = db.Column(db.Float)  # kcal
    protein_percent = db.Column(db.Float)  # percentage
    fat_percent = db.Column(db.Float)  # percentage
    fiber_percent = db.Column(db.Float)  # percentage
    
    # Frequency
    frequency = db.Column(db.String(50), nullable=False)  # Daily, Weekly, Occasionally
    meals_per_day = db.Column(db.Integer, default=2)
    
    # Health tracking
    is_main_food = db.Column(db.Boolean, default=False)  # Primary diet
    is_supplement = db.Column(db.Boolean, default=False)  # Treats/supplements
    notes = db.Column(db.Text)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationship
    pet = db.relationship('Pet', backref=db.backref('diet_records', lazy=True, cascade='all, delete-orphan'))
    
    def __repr__(self):
        return f'<DietRecord {self.food_name} for pet {self.pet_id}>'


class DietSuggestion(db.Model):
    __tablename__ = 'diet_suggestions'
    
    id = db.Column(db.Integer, primary_key=True)
    species = db.Column(db.String(50), nullable=False)  # Dog, Cat, Rabbit, etc.
    age_range = db.Column(db.String(50), nullable=False)  # Puppy, Adult, Senior, etc.
    health_condition = db.Column(db.String(100), nullable=False)  # Normal, Overweight, Underweight, Allergic, etc.
    
    # Recommendations
    recommended_protein = db.Column(db.String(50))  # e.g., "18-25%"
    recommended_fat = db.Column(db.String(50))  # e.g., "5-10%"
    recommended_calories = db.Column(db.String(100))  # e.g., "800-1200 kcal/day"
    
    suggested_foods = db.Column(db.Text)  # JSON or comma-separated
    foods_to_avoid = db.Column(db.Text)  # Foods that are harmful
    
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<DietSuggestion {self.species} - {self.age_range}>'
