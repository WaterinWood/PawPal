"""Demo account with realistic, date-relative sample data.

The demo is rebuilt whenever it was last seeded on a different day, so dates
("booster due in 3 weeks", "5-day streak") always look current.
"""
import secrets
from datetime import date, datetime, timedelta, time

from app import db
from app.models.user import User
from app.models.pet import Pet
from app.models.care import CareLog, WeightLog, HealthCheckin, VetQuestion, AssistantMessage, AlertOutcome
from app.models.medication import Medication, FeedingSchedule
from app.models.vaccination import Vaccination
from app.models.allergy import Allergy
from app.models.reminder import Reminder
from app.models.appointment import Appointment
from app.models.activity import PetActivity
from app.models.health import HealthRecord
from app.models.social import Post
from app.models.expense import Expense
from app.services import care_engine as ce
from app.timeutil import local_today, local_now  # noqa: F401

DEMO_USERNAME = 'demo'


def _years_ago(years, extra_days=0):
    today = local_today()
    try:
        d = today.replace(year=today.year - years)
    except ValueError:  # 29 Feb
        d = today.replace(year=today.year - years, day=28)
    return d + timedelta(days=extra_days)


DEMO_EMAIL = 'demo@pawpal.example'
RESERVED_USERNAMES = {'demo', 'pawpal', 'admin', 'administrator', 'root', 'support'}


def is_reserved_username(name):
    n = (name or '').strip().lower()
    return n in RESERVED_USERNAMES or n.startswith('pawpal-demo')


def adoptable(user):
    """Only an account created by an earlier PawPal version is adopted as the demo: it has the
    reserved demo email AND the old demo username. Registration can't claim either any more."""
    return bool(user) and (user.email or '').lower() == DEMO_EMAIL and user.username in ('demo', 'pawpal-demo')


def get_or_create_demo_user():
    """The shared demo account is identified by a flag — never by username — so a real user who
    happens to be called "demo" is never logged into or wiped."""
    user = User.query.filter_by(is_demo=True).first()
    if not user:
        # adopt a demo account created by an earlier PawPal version (it used this reserved email)
        user = User.query.filter(db.func.lower(User.email) == DEMO_EMAIL).first()
        if user and not adoptable(user):
            user = None          # an ordinary account that happens to use this email: never touch it
            email = f'demo+{secrets.token_hex(4)}@pawpal.example'
        else:
            email = DEMO_EMAIL
        if user:
            user.is_demo = True
            if user.username == 'demo':
                user.username = 'pawpal-demo'
        else:
            name = 'pawpal-demo'
            while User.query.filter_by(username=name).first():
                name = f'pawpal-demo-{secrets.token_hex(2)}'
            user = User(username=name, email=email, is_demo=True)
            user.set_password(secrets.token_urlsafe(24))  # nobody can log in with a password
            db.session.add(user)
        db.session.commit()
    if user.demo_seeded_on != local_today() or not Pet.query.filter_by(owner_id=user.id).first():
        from sqlalchemy.exc import IntegrityError
        try:
            seed_demo(user)
        except IntegrityError:
            # another request rebuilt the demo at the same moment; theirs wins, ours is discarded
            db.session.rollback()
    return user


def seed_demo(user):
    """Wipe the user's pets & posts and build the demo household."""
    # ORM deletes so comments and likes cascade (a bulk .delete() would bypass the cascade)
    for post in Post.query.filter_by(user_id=user.id).all():
        db.session.delete(post)
    for p in Pet.query.filter_by(owner_id=user.id).all():
        for post in Post.query.filter_by(pet_id=p.id).all():
            db.session.delete(post)
        db.session.delete(p)
    AssistantMessage.query.filter_by(user_id=user.id).delete()
    user.calendar_token = user.calendar_token or secrets.token_urlsafe(18)
    db.session.flush()

    today = local_today()
    now = local_now()

    # ------------------------------------------------------------------ Mochi
    mochi = Pet(owner_id=user.id, name='Mochi', species='Dog', breed='Shiba Inu', size='Medium', sex='Male',
                neutered=True, birthdate=_years_ago(4, extra_days=9), weight=10.9,
                color_markings='Red sesame coat, white "urajiro" chest and cheeks, curled tail',
                temperament='Independent, polite with people, unsure of big dogs',
                quirks='Escape artist — always double-check the gate. Screams dramatically at nail trims '
                       '(he is fine). Will not walk in the rain. Loves frozen blueberries.',
                vet_name='Dr. Priya Raman', vet_clinic='Happy Paws Veterinary Clinic', vet_phone='+65 6123 4567',
                emergency_name='Alex (owner)', emergency_phone='+65 9123 4567',
                activity_level='normal', body_condition=5, food_kcal=365, food_unit='100g')
    mochi.ensure_token()
    mochi.ensure_sitter_token()
    db.session.add(mochi)

    # ------------------------------------------------------------------ Luna
    luna = Pet(owner_id=user.id, name='Luna', species='Cat', breed='British Shorthair', sex='Female', neutered=True,
               birthdate=_years_ago(12, extra_days=-40), weight=4.1,
               color_markings='Blue-grey, copper eyes',
               temperament='Gentle, likes quiet rooms, hides from visitors for the first hour',
               quirks='Only drinks from the fountain in the kitchen. Takes pills hidden in a pill pocket — '
                      'give the pill first, then a plain treat.',
               vet_name='Dr. Priya Raman', vet_clinic='Happy Paws Veterinary Clinic', vet_phone='+65 6123 4567',
               emergency_name='Alex (owner)', emergency_phone='+65 9123 4567',
               activity_level='low', body_condition=4)
    luna.ensure_token()
    luna.ensure_sitter_token()
    db.session.add(luna)

    # ------------------------------------------------------------------ Biscuit
    biscuit = Pet(owner_id=user.id, name='Biscuit', species='Rabbit', breed='Holland Lop', sex='Male',
                  birthdate=_years_ago(2, extra_days=-120), weight=1.8,
                  temperament='Curious, binkies when happy')
    biscuit.ensure_token()
    biscuit.ensure_sitter_token()
    db.session.add(biscuit)
    db.session.flush()

    # ---- feeding
    db.session.add_all([
        FeedingSchedule(pet_id=mochi.id, food_name='Orijen Small Breed', food_type='Dry', amount='90g',
                        frequency='Twice daily', time_1='08:00', time_2='18:30',
                        dietary_restrictions='No chicken'),
        FeedingSchedule(pet_id=luna.id, food_name='Hill\'s k/d wet food', food_type='Wet', amount='1/2 can',
                        frequency='Twice daily', time_1='07:00', time_2='19:00'),
        FeedingSchedule(pet_id=biscuit.id, food_name='Oxbow adult pellets', food_type='Pellets', amount='2 tbsp',
                        frequency='Once daily', time_1='08:30'),
    ])

    # ---- medication
    db.session.add_all([
        Medication(pet_id=mochi.id, name='Apoquel', dosage='5.4 mg', frequency='Twice daily',
                   start_date=today - timedelta(days=10), end_date=today + timedelta(days=18),
                   reason='Itchy skin flare-up', prescribed_by='Dr. Raman', is_active=True),
        Medication(pet_id=mochi.id, name='NexGard Spectra', dosage='1 chew', frequency='Monthly',
                   start_date=today - timedelta(days=62), reason='Flea, tick & heartworm prevention', is_active=True),
        Medication(pet_id=luna.id, name='Methimazole', dosage='2.5 mg', frequency='Twice daily',
                   start_date=today - timedelta(days=75), reason='Hyperthyroidism', prescribed_by='Dr. Raman',
                   is_active=True),
    ])
    # monthly chew is due today: align start date's day-of-month with today
    db.session.flush()
    apoquel = Medication.query.filter_by(pet_id=mochi.id, name='Apoquel').first()
    apoquel.supply_doses, apoquel.supply_counted_on = 8, today          # 2/day -> runs out in 4 days
    methimazole = Medication.query.filter_by(pet_id=luna.id, name='Methimazole').first()
    methimazole.supply_doses, methimazole.supply_counted_on = 46, today - timedelta(days=3)
    nex = Medication.query.filter_by(pet_id=mochi.id, name='NexGard Spectra').first()
    m = today.month - 2
    y = today.year
    while m <= 0:
        m += 12
        y -= 1
    try:
        nex.start_date = date(y, m, today.day)
    except ValueError:
        nex.start_date = date(y, m, 28)

    # ---- vaccinations
    db.session.add_all([
        Vaccination(pet_id=mochi.id, vaccine_name='DHPP', vaccine_type='Core', administered_date=today - timedelta(days=345),
                    next_booster_date=today + timedelta(days=20), clinic_name='Happy Paws Veterinary Clinic'),
        Vaccination(pet_id=mochi.id, vaccine_name='Rabies', vaccine_type='Core', administered_date=today - timedelta(days=700),
                    next_booster_date=today + timedelta(days=395), clinic_name='Happy Paws Veterinary Clinic'),
        Vaccination(pet_id=mochi.id, vaccine_name='Leptospirosis', vaccine_type='Non-core', administered_date=today - timedelta(days=345),
                    next_booster_date=today + timedelta(days=20), clinic_name='Happy Paws Veterinary Clinic'),
        Vaccination(pet_id=luna.id, vaccine_name='FVRCP', vaccine_type='Core', administered_date=today - timedelta(days=380),
                    next_booster_date=today - timedelta(days=15), clinic_name='Happy Paws Veterinary Clinic'),
    ])

    # ---- allergies
    db.session.add_all([
        Allergy(pet_id=mochi.id, allergen_name='Chicken', allergen_type='Food', severity='Moderate',
                symptoms='Itchy paws and ears, red belly'),
        Allergy(pet_id=luna.id, allergen_name='Amoxicillin', allergen_type='Medication', severity='Severe',
                symptoms='Facial swelling and vomiting'),
    ])

    # ---- weight history
    mochi_w = [(240, 10.2), (180, 10.4), (120, 10.5), (75, 10.8), (40, 11.0), (12, 10.9)]
    luna_w = [(300, 4.7), (210, 4.7), (150, 4.6), (90, 4.6), (45, 4.35), (8, 4.1)]
    for days_ago, w in mochi_w:
        db.session.add(WeightLog(pet_id=mochi.id, weight_kg=w, logged_on=today - timedelta(days=days_ago)))
    for days_ago, w in luna_w:
        db.session.add(WeightLog(pet_id=luna.id, weight_kg=w, logged_on=today - timedelta(days=days_ago)))

    # ---- vet history & appointments
    db.session.add_all([
        HealthRecord(pet_id=luna.id, record_type='Checkup', description='Senior wellness exam + bloods. T4 elevated → started methimazole.',
                     date=now - timedelta(days=76), veterinarian='Dr. Raman', clinic_name='Happy Paws Veterinary Clinic'),
        HealthRecord(pet_id=mochi.id, record_type='Checkup', description='Annual exam. Mild skin allergy flare.',
                     date=now - timedelta(days=345), veterinarian='Dr. Raman', clinic_name='Happy Paws Veterinary Clinic'),
        Appointment(pet_id=mochi.id, title='Annual wellness exam + DHPP booster',
                    date=datetime.combine(today + timedelta(days=5), time(10, 30)), duration=30,
                    appointment_type='Checkup', veterinarian='Dr. Raman', clinic_name='Happy Paws Veterinary Clinic',
                    clinic_phone='+65 6123 4567', status='scheduled'),
        Appointment(pet_id=luna.id, title='Thyroid re-check (T4 blood test)',
                    date=datetime.combine(today + timedelta(days=12), time(16, 0)), duration=20,
                    appointment_type='Checkup', veterinarian='Dr. Raman', clinic_name='Happy Paws Veterinary Clinic',
                    clinic_phone='+65 6123 4567', status='scheduled'),
    ])

    # ---- activities (last week)
    walks = [(0, 25, 'Morning walk — Botanic Gardens loop', 'Happy'), (1, 45, 'Long weekend sniffari', 'Energetic'),
             (1, 20, 'Evening walk', 'Calm'), (2, 30, 'Morning walk', 'Happy'), (3, 35, 'Park + fetch', 'Playful'),
             (4, 25, 'Morning walk', 'Calm'), (5, 40, 'Beach walk', 'Energetic'), (6, 20, 'Rainy short walk', 'Lazy')]
    for d, mins, title, mood in walks:
        db.session.add(PetActivity(pet_id=mochi.id, activity_type='Walk', title=title,
                                   activity_date=today - timedelta(days=d), duration_minutes=mins, mood=mood,
                                   intensity='Moderate', distance_km=round(mins / 15, 1)))
    for d in (0, 2, 3, 5):
        db.session.add(PetActivity(pet_id=luna.id, activity_type='Play', title='Wand toy session',
                                   activity_date=today - timedelta(days=d), duration_minutes=12, mood='Playful'))

    # ---- reminders
    db.session.add_all([
        Reminder(user_id=user.id, pet_id=mochi.id, reminder_type='custom', title='Order more Orijen (1 bag left)',
                 reminder_date=today, priority='normal'),
        Reminder(user_id=user.id, pet_id=biscuit.id, reminder_type='custom', title='Deep-clean Biscuit\'s pen',
                 reminder_date=today - timedelta(days=1), priority='normal'),
        Reminder(user_id=user.id, pet_id=luna.id, reminder_type='grooming', title='Trim Luna\'s nails',
                 reminder_date=today + timedelta(days=3), priority='low'),
    ])

    # ---- daily check-ins (last 8 weeks, not today: leave today for the visitor to try).
    # Eight weeks lets PawPal learn each pet's own normal (see services/baseline.py):
    # Mochi is usually bouncy but has been flatter this week; Luna's appetite has dipped
    # (and she is losing weight); Biscuit is steady.
    for d in range(1, 57):
        day = today - timedelta(days=d)
        if d <= 7:
            mochi_energy = 3 if d == 4 else 2
        else:
            mochi_energy = 2 if d % 6 == 0 else 3
        db.session.add(HealthCheckin(pet_id=mochi.id, checkin_date=day, appetite=3 if d % 5 == 0 else 2, energy=mochi_energy,
                                     stool='diarrhoea' if d in (41, 42) else 'normal', vomited=False,
                                     note='Scratching ears again' if d == 9 else ('Bit quieter on walks' if d == 2 else None)))
        luna_low = d in (1, 2, 6)
        db.session.add(HealthCheckin(pet_id=luna.id, checkin_date=day, appetite=1 if luna_low else 2,
                                     energy=2, stool='normal' if d not in (6, 33) else 'soft', vomited=(d in (6, 30, 31)),
                                     note='Left half her dinner' if d == 1 else ('Hairball?' if d in (6, 30) else None)))
        if d % 3:   # Biscuit gets checked most days
            db.session.add(HealthCheckin(pet_id=biscuit.id, checkin_date=day, appetite=2, energy=3 if d % 2 else 2, stool='normal'))
    # What happened after earlier alerts (the owner's answers to "What happened?")
    db.session.add_all([
        AlertOutcome(pet_id=mochi.id, source='rule', signal='stool', since=today - timedelta(days=42),
                     outcome='vet_clear', note='New treats; back to normal in 3 days', species='Dog'),
        AlertOutcome(pet_id=luna.id, source='rule', signal='vomit', since=today - timedelta(days=31),
                     outcome='resolved', note='Hairballs; added a hairball paste', species='Cat'),
    ])
    db.session.add_all([
        VetQuestion(pet_id=luna.id, text='Could her weight loss mean the methimazole dose needs adjusting?'),
        VetQuestion(pet_id=luna.id, text='Is she due for a dental check?'),
        VetQuestion(pet_id=mochi.id, text='Is there a chicken-free food you recommend for his skin?'),
    ])

    # ---- expenses
    for days_ago, pet, typ, cat, amt, desc in [
        (76, luna, 'Vet', 'Medical', 285.0, 'Senior exam + blood panel'),
        (70, luna, 'Medication', 'Medical', 48.0, 'Methimazole 90 tabs'),
        (40, mochi, 'Food', 'Food', 89.0, 'Orijen 6kg'),
        (25, biscuit, 'Supplies', 'Supplies', 35.0, 'Hay + pellets'),
        (10, mochi, 'Medication', 'Medical', 72.0, 'Apoquel 30 tabs'),
        (4, luna, 'Food', 'Food', 64.0, 'k/d wet food case'),
    ]:
        db.session.add(Expense(pet_id=pet.id, owner_id=user.id, expense_type=typ, category=cat, amount=amt,
                               description=desc, expense_date=today - timedelta(days=days_ago), payment_method='Card'))

    # ---- community posts
    db.session.add_all([
        Post(user_id=user.id, pet_id=mochi.id, created_at=now - timedelta(hours=5),
             content='Mochi discovered that frozen blueberries exist. He will now sit politely in front of the freezer '
                     'for, apparently, the rest of his life. 🫐🐕'),
        Post(user_id=user.id, pet_id=luna.id, created_at=now - timedelta(days=2),
             content='PSA for cat people: the Safety Center reminded me that lilies — even the pollen — are an emergency '
                     'for cats. Gave my bouquet to a neighbour. 🌷❌🐈'),
    ])
    user.demo_seeded_on = today
    db.session.commit()

    # The demo household has "existed" for a while, so its history and streak make sense.
    long_ago = datetime.utcnow() - timedelta(days=400)
    for pet in (mochi, luna, biscuit):
        pet.created_at = long_ago
    for row in FeedingSchedule.query.filter(FeedingSchedule.pet_id.in_([mochi.id, luna.id, biscuit.id])).all():
        row.created_at = long_ago
    for row in Medication.query.filter(Medication.pet_id.in_([mochi.id, luna.id, biscuit.id])).all():
        row.created_at = long_ago
    db.session.commit()

    # ---- care history: a 5-day streak, a missed day before it, and a half-done today
    for days_ago in range(1, 9):
        d = today - timedelta(days=days_ago)
        for pet in (mochi, luna, biscuit):
            tasks = ce.routine_for(pet, d)
            if days_ago == 6:
                tasks = tasks[: len(tasks) // 2]   # the day the streak broke
            elif days_ago in (2, 4) and pet is biscuit:
                tasks = tasks[:-1]                  # tiny slip, still above 80%
            for t in tasks:
                db.session.add(CareLog(pet_id=pet.id, task_key=t['key'], log_date=d, done_by=user.username,
                                       done_at=datetime.combine(d, time(8, 0))))
    for pet, who in ((mochi, user.username), (luna, 'Sitter · Sam')):
        for t in ce.routine_for(pet, today):
            if t['slot'] == 'morning':
                db.session.add(CareLog(pet_id=pet.id, task_key=t['key'], log_date=today, done_by=who))
    db.session.commit()
    return user
