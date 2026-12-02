from app import db
from datetime import datetime

class Expense(db.Model):
    __tablename__ = 'expenses'
    
    id = db.Column(db.Integer, primary_key=True)
    pet_id = db.Column(db.Integer, db.ForeignKey('pets.id'), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    expense_type = db.Column(db.String(50), nullable=False)  # Vet, Grooming, Food, Supplies, Insurance, Training, Other
    category = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    
    amount = db.Column(db.Float, nullable=False)
    currency = db.Column(db.String(3), default='USD')
    
    expense_date = db.Column(db.Date, nullable=False)
    payment_method = db.Column(db.String(50))  # Cash, Credit Card, Debit Card, Bank Transfer, Check
    
    receipt_path = db.Column(db.String(300))  # File path to receipt
    invoice_number = db.Column(db.String(50))
    vendor_name = db.Column(db.String(100))
    
    reimbursable = db.Column(db.Boolean, default=False)
    reimbursed = db.Column(db.Boolean, default=False)
    reimbursement_date = db.Column(db.Date)
    
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    pet = db.relationship('Pet', backref=db.backref('expenses', cascade='all, delete-orphan'))
    owner = db.relationship('User', backref='pet_expenses')
    
    def __repr__(self):
        return f'<Expense {self.category} - ${self.amount}>'
