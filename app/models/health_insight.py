from app import db
from datetime import datetime

class HealthInsight(db.Model):
    __tablename__ = 'health_insights'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    insight_type = db.Column(db.String(50), nullable=False)  # 'alert', 'trend', 'recommendation', 'prediction'
    severity = db.Column(db.String(20), default='info')  # 'critical', 'warning', 'info'
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=False)
    recommendation = db.Column(db.Text)
    
    # Analysis details
    analysis_data = db.Column(db.JSON)  # Store analysis metrics and data
    
    # Status tracking
    is_read = db.Column(db.Boolean, default=False)
    is_resolved = db.Column(db.Boolean, default=False)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    resolved_at = db.Column(db.DateTime)
    
    # Foreign key relationship
    pet = db.relationship('Pet', backref=db.backref('health_insights', cascade='all, delete-orphan'), lazy=True)
    
    def __repr__(self):
        return f'<HealthInsight {self.title}>'
