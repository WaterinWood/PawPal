from app import db
from datetime import datetime

class MedicalDocument(db.Model):
    __tablename__ = 'medical_documents'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    
    document_type = db.Column(db.String(50), nullable=False)  # Prescription, Lab Result, X-ray, Diagnosis, Discharge Summary
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    
    file_name = db.Column(db.String(200))  # PDF/image file
    file_path = db.Column(db.String(300))
    file_size = db.Column(db.Integer)  # in bytes
    
    issued_date = db.Column(db.Date)
    veterinarian = db.Column(db.String(100))
    clinic_name = db.Column(db.String(100))
    
    important = db.Column(db.Boolean, default=False)
    archived = db.Column(db.Boolean, default=False)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    pet = db.relationship('Pet', backref=db.backref('medical_documents', cascade='all, delete-orphan'))
    
    def __repr__(self):
        return f'<MedicalDocument {self.title}>'
