from app import db
from datetime import datetime, date
import secrets


def _new_token():
    return secrets.token_urlsafe(9)


class Pet(db.Model):
    __tablename__ = 'pets'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    species = db.Column(db.String(50), nullable=False)  # Dog, Cat, Rabbit, etc.
    breed = db.Column(db.String(100))
    age = db.Column(db.Float)
    weight = db.Column(db.Float)  # in kg
    birthdate = db.Column(db.Date)
    microchip_id = db.Column(db.String(50), unique=True)
    photo_filename = db.Column(db.String(200))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # --- Profile extras (used by the care engine) ---
    sex = db.Column(db.String(10))            # Male / Female
    neutered = db.Column(db.Boolean)
    size = db.Column(db.String(10))           # Small / Medium / Large / Giant (dogs)
    color_markings = db.Column(db.String(200))
    temperament = db.Column(db.String(200))   # e.g. "Friendly, shy with men"
    quirks = db.Column(db.Text)               # sitter notes: "Hides under the bed during storms"

    # --- Passport / emergency info ---
    share_token = db.Column(db.String(32), unique=True, index=True)   # public passport link
    sitter_token = db.Column(db.String(32), unique=True, index=True)  # private sitter link (can tick tasks)
    vet_name = db.Column(db.String(120))
    vet_clinic = db.Column(db.String(160))
    vet_phone = db.Column(db.String(40))
    emergency_name = db.Column(db.String(120))
    emergency_phone = db.Column(db.String(40))

    # --- What the public passport shows (private by default) ---
    public_microchip = db.Column(db.Boolean, default=False)
    public_quirks = db.Column(db.Boolean, default=False)
    public_med_reasons = db.Column(db.Boolean, default=False)

    # --- Lost mode ---
    lost_mode = db.Column(db.Boolean, default=False)
    lost_since = db.Column(db.DateTime)
    lost_area = db.Column(db.String(200))
    lost_note = db.Column(db.Text)

    # --- Nutrition ---
    activity_level = db.Column(db.String(12))   # low / normal / high / working
    body_condition = db.Column(db.Integer)      # 1-9 body condition score (5 = ideal)
    food_kcal = db.Column(db.Float)             # kcal per unit of main food
    food_unit = db.Column(db.String(12))        # cup / 100g / can / pouch

    # Foreign key
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    # Relationships
    health_records = db.relationship('HealthRecord', backref='pet', lazy=True, cascade='all, delete-orphan')
    appointments = db.relationship('Appointment', backref='pet', lazy=True, cascade='all, delete-orphan')
    medications = db.relationship('Medication', backref='pet', lazy=True, cascade='all, delete-orphan')
    feeding_schedule = db.relationship('FeedingSchedule', backref='pet', lazy=True, cascade='all, delete-orphan')

    # ----- helpers -----
    def ensure_token(self):
        if not self.share_token:
            self.share_token = _new_token()
        return self.share_token

    def regenerate_token(self):
        self.share_token = _new_token()
        return self.share_token

    def ensure_sitter_token(self):
        if not self.sitter_token:
            self.sitter_token = _new_token()
        return self.sitter_token

    def regenerate_sitter_token(self):
        self.sitter_token = _new_token()
        return self.sitter_token

    @property
    def emoji(self):
        return {
            'Dog': '🐕', 'Cat': '🐈', 'Rabbit': '🐇', 'Bird': '🦜', 'Fish': '🐠',
            'Hamster': '🐹', 'Guinea Pig': '🐹', 'Turtle': '🐢', 'Reptile': '🦎',
        }.get(self.species, '🐾')

    @property
    def accent(self):
        """A stable colour per pet, used for avatars and charts."""
        palette = ['#0f766e', '#c2410c', '#7c3aed', '#be185d', '#1d4ed8', '#4d7c0f', '#b45309']
        return palette[(self.id or 0) % len(palette)]

    @property
    def age_years(self):
        """Age in years, preferring the birthdate when we have one."""
        if self.birthdate:
            from app.timeutil import local_today
            return round((local_today() - self.birthdate).days / 365.25, 1)
        return self.age

    @property
    def age_label(self):
        if self.birthdate:
            from app.timeutil import local_today
            today = local_today()
            months = (today.year - self.birthdate.year) * 12 + today.month - self.birthdate.month
            if today.day < self.birthdate.day:
                months -= 1
        elif self.age is not None:
            months = int(round(self.age * 12))
        else:
            return None
        months = max(months, 0)
        if months < 12:
            from app.services.care_engine import _t
            n = max(months, 1)
            return _t('%(n)s month', n=n) if n == 1 else _t('%(n)s months', n=n)
        from app.services.care_engine import _t
        years = months // 12
        return _t('%(n)s year', n=years) if years == 1 else _t('%(n)s years', n=years)

    def __repr__(self):
        return f'<Pet {self.name}>'
