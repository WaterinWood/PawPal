from app import db
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(200), nullable=True)
    google_id = db.Column(db.String(200), unique=True, nullable=True, index=True)
    apple_id = db.Column(db.String(200), unique=True, nullable=True, index=True)
    created_at = db.Column(db.DateTime, default=db.func.now())
    calendar_token = db.Column(db.String(32), unique=True, index=True)  # private ICS feed
    is_demo = db.Column(db.Boolean, default=False)       # the shared /demo account (never a real user)
    demo_seeded_on = db.Column(db.Date)                   # local date the demo data was last rebuilt
    
    # Relationships
    pets = db.relationship('Pet', backref='owner', lazy=True, cascade='all, delete-orphan')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def __repr__(self):
        return f'<User {self.username}>'
