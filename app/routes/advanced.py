from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash
from flask_login import login_required, current_user
from app.models.pet import Pet
from app.models.vaccination import Vaccination
from app.models.medical_document import MedicalDocument
from app.models.allergy import Allergy
from app.models.expense import Expense
from app.models.insurance import Insurance
from app.models.exercise_goal import ExerciseGoal
from app.models.behavior import BehaviorRecord
from app.models.grooming import Grooming
from app.models.photo import PetPhoto
from app.models.telemedicine import TelemedicineConsultation
from app.models.vet_review import VetReview
from app.models.pet_event import PetEvent
from app.models.breeding import BreedingRecord
from app import db
from datetime import datetime, timedelta
from app.services.health_ml import train_and_save_model_with_info, predict_pet_risk

advanced_bp = Blueprint('advanced', __name__, url_prefix='/advanced')

# ==================== VACCINATION TRACKING ====================
@advanced_bp.route('/vaccinations/<int:pet_id>')
@login_required
def vaccinations(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Permission denied', 'error')
        return redirect(url_for('pets.dashboard'))
    
    vaccinations = Vaccination.query.filter_by(pet_id=pet_id).order_by(Vaccination.administered_date.desc()).all()
    upcoming = [v for v in vaccinations if v.next_booster_date and v.next_booster_date >= datetime.now().date()]
    overdue = [v for v in vaccinations if v.next_booster_date and v.next_booster_date < datetime.now().date()]
    
    # Vaccinations now live in the Care Hub
    return redirect(url_for('care.hub', pet_id=pet_id, tab='health'))

@advanced_bp.route('/vaccinations/<int:pet_id>/add', methods=['POST'])
@login_required
def add_vaccination(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        return jsonify({'error': 'Permission denied'}), 403
    
    vac = Vaccination(
        pet_id=pet_id,
        vaccine_name=request.form.get('vaccine_name'),
        vaccine_type=request.form.get('vaccine_type'),
        administered_date=datetime.strptime(request.form.get('administered_date'), '%Y-%m-%d').date() if request.form.get('administered_date') else None,
        expiry_date=datetime.strptime(request.form.get('expiry_date'), '%Y-%m-%d').date() if request.form.get('expiry_date') else None,
        next_booster_date=datetime.strptime(request.form.get('next_booster_date'), '%Y-%m-%d').date() if request.form.get('next_booster_date') else None,
        veterinarian=request.form.get('veterinarian'),
        clinic_name=request.form.get('clinic_name'),
        batch_number=request.form.get('batch_number'),
        notes=request.form.get('notes')
    )
    db.session.add(vac)
    db.session.commit()
    flash(f'Vaccination {vac.vaccine_name} added successfully!', 'success')
    return redirect(url_for('care.hub', pet_id=pet_id, tab='health'))

# ==================== MEDICAL DOCUMENTS ====================
@advanced_bp.route('/documents/<int:pet_id>')
@login_required
def documents(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Permission denied', 'error')
        return redirect(url_for('pets.dashboard'))
    
    documents = MedicalDocument.query.filter_by(pet_id=pet_id, archived=False).order_by(MedicalDocument.issued_date.desc()).all()
    important_docs = [d for d in documents if d.important]
    
    return render_template('advanced/documents.html', pet=pet, documents=documents, important_docs=important_docs)

# ==================== ALLERGIES ====================
@advanced_bp.route('/allergies/<int:pet_id>')
@login_required
def allergies(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Permission denied', 'error')
        return redirect(url_for('pets.dashboard'))
    
    allergies = Allergy.query.filter_by(pet_id=pet_id).order_by(Allergy.severity.desc()).all()
    severe = [a for a in allergies if a.severity == 'Severe']
    
    # Allergies now live in the Care Hub
    return redirect(url_for('care.hub', pet_id=pet_id, tab='health'))

# ==================== EXPENSE TRACKER ====================
@advanced_bp.route('/expenses', methods=['GET', 'POST'])
@login_required
def expenses():
    if request.method == 'POST':
        try:
            expense = Expense(
                owner_id=current_user.id,
                pet_id=request.form.get('pet_id') if request.form.get('pet_id') else None,
                category=request.form.get('category'),
                description=request.form.get('description', ''),
                expense_type=request.form.get('expense_type'),
                amount=float(request.form.get('amount')),
                expense_date=datetime.strptime(request.form.get('expense_date'), '%Y-%m-%d').date(),
                payment_method=request.form.get('payment_method', 'Cash'),
                notes=request.form.get('notes', '')
            )
            db.session.add(expense)
            db.session.commit()
            flash('Expense added successfully!', 'success')
        except Exception as e:
            flash(f'Error adding expense: {str(e)}', 'error')
        return redirect(url_for('advanced.expenses'))
    
    user_pets = Pet.query.filter_by(owner_id=current_user.id).all()
    pet_id = request.args.get('pet_id', type=int)
    
    if pet_id:
        expenses = Expense.query.filter_by(owner_id=current_user.id, pet_id=pet_id).order_by(Expense.expense_date.desc()).all()
        selected_pet = Pet.query.get(pet_id)
    else:
        expenses = Expense.query.filter_by(owner_id=current_user.id).order_by(Expense.expense_date.desc()).all()
        selected_pet = None
    
    # Calculate stats
    total_expense = sum(e.amount for e in expenses)
    monthly_avg = total_expense / 12 if len(expenses) > 0 else 0
    
    # Group by type
    by_type = {}
    for expense in expenses:
        if expense.expense_type not in by_type:
            by_type[expense.expense_type] = 0
        by_type[expense.expense_type] += expense.amount
    
    return render_template('advanced/expenses.html', expenses=expenses, user_pets=user_pets, 
                         selected_pet=selected_pet, total=total_expense, monthly_avg=monthly_avg, by_type=by_type)

# ==================== INSURANCE MANAGEMENT ====================
@advanced_bp.route('/insurance')
@login_required
def insurance_policies():
    user_pets = Pet.query.filter_by(owner_id=current_user.id).all()
    policies = Insurance.query.filter_by(owner_id=current_user.id).all()
    active_policies = [p for p in policies if p.is_active and not p.is_expired()]
    
    return render_template('advanced/insurance.html', policies=policies, active_policies=active_policies, pets=user_pets)

# ==================== EXERCISE GOALS ====================
@advanced_bp.route('/exercise-goals/<int:pet_id>')
@login_required
def exercise_goals(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Permission denied', 'error')
        return redirect(url_for('pets.dashboard'))
    
    goals = ExerciseGoal.query.filter_by(pet_id=pet_id).all()
    active_goals = [g for g in goals if not g.is_completed]
    completed_goals = [g for g in goals if g.is_completed]
    
    return render_template('advanced/exercise_goals.html', pet=pet, active_goals=active_goals, completed_goals=completed_goals)

# ==================== BEHAVIORAL TRACKING ====================
@advanced_bp.route('/behavior/<int:pet_id>')
@login_required
def behavior_tracking(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Permission denied', 'error')
        return redirect(url_for('pets.dashboard'))
    
    records = BehaviorRecord.query.filter_by(pet_id=pet_id).order_by(BehaviorRecord.observed_date.desc()).all()
    recent = records[:10]
    
    return render_template('advanced/behavior.html', pet=pet, records=records, recent_records=recent)

# ==================== GROOMING SCHEDULE ====================
@advanced_bp.route('/grooming/<int:pet_id>')
@login_required
def grooming_schedule(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Permission denied', 'error')
        return redirect(url_for('pets.dashboard'))
    
    grooming_records = Grooming.query.filter_by(pet_id=pet_id).order_by(Grooming.scheduled_date.desc()).all()
    upcoming = [g for g in grooming_records if g.status == 'scheduled' and g.scheduled_date >= datetime.now().date()]
    completed = [g for g in grooming_records if g.status == 'completed']
    
    return render_template('advanced/grooming.html', pet=pet, upcoming=upcoming, completed=completed, all_records=grooming_records)

# ==================== PHOTO TIMELINE ====================
@advanced_bp.route('/photos/<int:pet_id>')
@login_required
def photo_timeline(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Permission denied', 'error')
        return redirect(url_for('pets.dashboard'))
    
    photos = PetPhoto.query.filter_by(pet_id=pet_id).order_by(PetPhoto.photo_date.desc()).all()
    milestones = [p for p in photos if p.is_milestone]
    favorites = [p for p in photos if p.is_favorite]
    
    return render_template('advanced/photos.html', pet=pet, photos=photos, milestones=milestones, favorites=favorites)

# ==================== TELEMEDICINE ====================
@advanced_bp.route('/telemedicine/<int:pet_id>')
@login_required
def telemedicine_consultations(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Permission denied', 'error')
        return redirect(url_for('pets.dashboard'))
    
    consultations = TelemedicineConsultation.query.filter_by(pet_id=pet_id).order_by(TelemedicineConsultation.scheduled_date.desc()).all()
    upcoming = [c for c in consultations if c.status == 'scheduled' and c.scheduled_date >= datetime.now()]
    completed = [c for c in consultations if c.status == 'completed']
    
    return render_template('advanced/telemedicine.html', pet=pet, upcoming=upcoming, completed=completed)

# ==================== VET REVIEWS ====================
@advanced_bp.route('/vet-reviews')
@login_required
def vet_reviews():
    reviews = VetReview.query.filter_by(owner_id=current_user.id).order_by(VetReview.created_at.desc()).all()
    
    # Get stats
    avg_rating = sum(r.rating for r in reviews if r.rating) / len([r for r in reviews if r.rating]) if any(r.rating for r in reviews) else 0
    
    return render_template('advanced/vet_reviews.html', reviews=reviews, avg_rating=avg_rating)

# ==================== PET EVENTS ====================
@advanced_bp.route('/events')
@login_required
def pet_events():
    user_pets = Pet.query.filter_by(owner_id=current_user.id).all()
    
    # Get events
    events = PetEvent.query.order_by(PetEvent.date).all()
    upcoming = [e for e in events if e.date >= datetime.now()]
    past = [e for e in events if e.date < datetime.now()]
    
    return render_template('advanced/events.html', events=upcoming, past_events=past, user_pets=user_pets)

# ==================== BREEDING RECORDS (for breeders) ====================
@advanced_bp.route('/breeding')
@login_required
def breeding_records():
    breedings = BreedingRecord.query.filter_by(breeder_id=current_user.id).order_by(BreedingRecord.breed_date.desc()).all()
    
    return render_template('advanced/breeding.html', breedings=breedings)


# ==================== ML PROTOTYPE ROUTES ====================
@advanced_bp.route('/ml/train', methods=['POST'])
@login_required
def ml_train():
    """Trigger training of the simple health ML prototype.

    Returns JSON status. Training requires sufficient historical data and
    should be protected behind authentication.
    """
    try:
        # Training runs inside the app context since this is a request handler.
        # Allow fallback so endpoint is always usable for demos.
        info = train_and_save_model_with_info(allow_synthetic_fallback=True)
        return jsonify({
            'status': 'trained',
            'used_synthetic': info['used_synthetic'],
            'sample_count': info['sample_count'],
            'model_path': info['model_path']
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@advanced_bp.route('/ml/predict/<int:pet_id>')
@login_required
def ml_predict(pet_id):
    """Return a risk probability for the given pet using the trained model."""
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        return jsonify({'error': 'Permission denied'}), 403

    try:
        prob = predict_pet_risk(pet_id)
        return jsonify({'pet_id': pet_id, 'risk_probability': prob}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500
