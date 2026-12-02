from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Pet, DietRecord, DietSuggestion, HealthRecord
from datetime import datetime

diet_bp = Blueprint('diet', __name__, url_prefix='/diet')


# Diet suggestions database - initialize on first request
def init_diet_suggestions():
    if DietSuggestion.query.count() == 0:
        suggestions = [
            # Dog suggestions
            DietSuggestion(
                species='Dog',
                age_range='Puppy (0-1 year)',
                health_condition='Normal',
                recommended_protein='22-32%',
                recommended_fat='8-15%',
                recommended_calories='1000-2000 kcal/day',
                suggested_foods='Puppy formula kibble, chicken, beef, salmon, sweet potato, rice',
                foods_to_avoid='Chocolate, onions, grapes, avocado, macadamia nuts, fatty foods'
            ),
            DietSuggestion(
                species='Dog',
                age_range='Adult (1-7 years)',
                health_condition='Normal',
                recommended_protein='18-25%',
                recommended_fat='5-10%',
                recommended_calories='800-1500 kcal/day',
                suggested_foods='High-quality kibble, chicken, beef, turkey, fish, vegetables, brown rice',
                foods_to_avoid='Chocolate, onions, grapes, avocado, salt, fatty meats'
            ),
            DietSuggestion(
                species='Dog',
                age_range='Senior (7+ years)',
                health_condition='Normal',
                recommended_protein='15-20%',
                recommended_fat='5-8%',
                recommended_calories='600-1200 kcal/day',
                suggested_foods='Senior formula kibble, lean chicken, fish, sweet potato, pumpkin',
                foods_to_avoid='Hard bones, fatty foods, too much salt, chocolate, grapes'
            ),
            DietSuggestion(
                species='Dog',
                age_range='Adult (1-7 years)',
                health_condition='Overweight',
                recommended_protein='25-30%',
                recommended_fat='5-8%',
                recommended_calories='600-1000 kcal/day',
                suggested_foods='Weight management kibble, lean chicken, fish, green beans, carrots',
                foods_to_avoid='High-fat treats, chocolate, grapes, avocado, table scraps'
            ),
            DietSuggestion(
                species='Dog',
                age_range='Adult (1-7 years)',
                health_condition='Underweight',
                recommended_protein='25-30%',
                recommended_fat='12-18%',
                recommended_calories='1500-2500 kcal/day',
                suggested_foods='High-calorie kibble, beef, salmon, chicken, sweet potato, pumpkin',
                foods_to_avoid='Low-calorie options, excessive fiber'
            ),
            
            # Cat suggestions
            DietSuggestion(
                species='Cat',
                age_range='Kitten (0-1 year)',
                health_condition='Normal',
                recommended_protein='30-40%',
                recommended_fat='10-15%',
                recommended_calories='200-300 kcal/day',
                suggested_foods='Kitten formula wet food, chicken, turkey, fish, kitten kibble',
                foods_to_avoid='Chocolate, onions, garlic, grapes, raisins, dog food, salt'
            ),
            DietSuggestion(
                species='Cat',
                age_range='Adult (1-7 years)',
                health_condition='Normal',
                recommended_protein='26-30%',
                recommended_fat='9-12%',
                recommended_calories='200-250 kcal/day',
                suggested_foods='High-quality wet food, chicken, turkey, salmon, quality kibble',
                foods_to_avoid='Dog food, chocolate, onions, garlic, grapes, processed meats'
            ),
            DietSuggestion(
                species='Cat',
                age_range='Senior (7+ years)',
                health_condition='Normal',
                recommended_protein='26-30%',
                recommended_fat='9-12%',
                recommended_calories='150-200 kcal/day',
                suggested_foods='Senior wet food, chicken, turkey, fish, vitamin supplements',
                foods_to_avoid='Hard kibble, fatty foods, dog food, chocolate, grapes'
            ),
            DietSuggestion(
                species='Cat',
                age_range='Adult (1-7 years)',
                health_condition='Hairball prone',
                recommended_protein='26-30%',
                recommended_fat='9-12%',
                recommended_calories='200-250 kcal/day',
                suggested_foods='Hairball control formula, wet food, fiber-rich options, pumpkin',
                foods_to_avoid='Low-fiber foods, excessive dry kibble'
            ),
            
            # Rabbit suggestions
            DietSuggestion(
                species='Rabbit',
                age_range='Young (0-1 year)',
                health_condition='Normal',
                recommended_protein='14-16%',
                recommended_fat='2-3%',
                recommended_calories='300-400 kcal/day',
                suggested_foods='Alfalfa hay, timothy hay, pellets, fresh vegetables, water',
                foods_to_avoid='Chocolate, avocado, onions, iceberg lettuce, pesticides'
            ),
            DietSuggestion(
                species='Rabbit',
                age_range='Adult (1-7 years)',
                health_condition='Normal',
                recommended_protein='12-14%',
                recommended_fat='2-3%',
                recommended_calories='200-300 kcal/day',
                suggested_foods='Timothy hay (80%), pellets, kale, spinach, carrots, parsley',
                foods_to_avoid='Alfalfa (too rich), chocolate, avocado, onions, grains'
            ),
        ]
        for suggestion in suggestions:
            db.session.add(suggestion)
        db.session.commit()


@diet_bp.before_request
def before_request():
    init_diet_suggestions()


def get_pet_age_range(pet):
    """Determine age range for diet suggestions"""
    if not pet.birthdate:
        return 'Adult'
    age = (datetime.now().date() - pet.birthdate).days / 365.25
    if age < 1:
        return 'Puppy' if pet.species.lower() in ['dog'] else 'Young'
    elif age >= 7:
        return 'Senior'
    return 'Adult'


def get_pet_health_condition(pet):
    """Determine health condition from health records"""
    # Check for weight issues from health records
    latest_health = HealthRecord.query.filter_by(pet_id=pet.id).order_by(HealthRecord.date.desc()).first()
    
    if latest_health and pet.weight:
        # Simple BMI calculation (this is simplified for demo)
        # In real app, you'd use breed-specific standards
        if pet.species.lower() == 'dog':
            # Rough healthy weight ranges by species
            if pet.weight > 30:  # Rough estimate for large dogs
                return 'Overweight'
            elif pet.weight < 5:
                return 'Underweight'
    
    # Check for specific health issues
    if latest_health and latest_health.notes:
        notes_lower = latest_health.notes.lower()
        if 'hairball' in notes_lower or 'hair' in notes_lower:
            return 'Hairball prone'
        if 'allerg' in notes_lower:
            return 'Allergic'
        if 'overweight' in notes_lower or 'obese' in notes_lower:
            return 'Overweight'
        if 'underweight' in notes_lower:
            return 'Underweight'
    
    return 'Normal'


@diet_bp.route('/pet/<int:pet_id>/diet', methods=['GET'])
@login_required
def pet_diet(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Unauthorized access', 'error')
        return redirect(url_for('pets.dashboard'))
    
    diet_records = DietRecord.query.filter_by(pet_id=pet_id).order_by(DietRecord.created_at.desc()).all()
    
    # Get diet suggestions
    age_range = get_pet_age_range(pet)
    health_condition = get_pet_health_condition(pet)
    
    suggestions = DietSuggestion.query.filter_by(
        species=pet.species,
        age_range=age_range,
        health_condition=health_condition
    ).first()
    
    # If no exact match, try just species and age
    if not suggestions:
        suggestions = DietSuggestion.query.filter_by(
            species=pet.species,
            age_range=age_range,
            health_condition='Normal'
        ).first()
    
    return render_template('diet/pet_diet.html', pet=pet, diet_records=diet_records, suggestions=suggestions)


@diet_bp.route('/pet/<int:pet_id>/add-diet', methods=['GET', 'POST'])
@login_required
def add_diet(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Unauthorized access', 'error')
        return redirect(url_for('pets.dashboard'))
    
    if request.method == 'POST':
        try:
            diet_record = DietRecord(
                pet_id=pet_id,
                food_name=request.form.get('food_name'),
                food_type=request.form.get('food_type'),
                brand=request.form.get('brand'),
                quantity_grams=float(request.form.get('quantity_grams', 0)),
                calories_per_serving=float(request.form.get('calories_per_serving', 0)) if request.form.get('calories_per_serving') else None,
                protein_percent=float(request.form.get('protein_percent', 0)) if request.form.get('protein_percent') else None,
                fat_percent=float(request.form.get('fat_percent', 0)) if request.form.get('fat_percent') else None,
                fiber_percent=float(request.form.get('fiber_percent', 0)) if request.form.get('fiber_percent') else None,
                frequency=request.form.get('frequency'),
                meals_per_day=int(request.form.get('meals_per_day', 2)),
                is_main_food=request.form.get('is_main_food') == 'on',
                is_supplement=request.form.get('is_supplement') == 'on',
                notes=request.form.get('notes')
            )
            db.session.add(diet_record)
            db.session.commit()
            flash(f'Diet record for {diet_record.food_name} added successfully!', 'success')
            return redirect(url_for('diet.pet_diet', pet_id=pet_id))
        except Exception as e:
            db.session.rollback()
            flash(f'Error adding diet record: {str(e)}', 'error')
    
    return render_template('diet/add_diet.html', pet=pet)


@diet_bp.route('/diet/<int:diet_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_diet(diet_id):
    diet_record = DietRecord.query.get_or_404(diet_id)
    pet = diet_record.pet
    
    if pet.owner_id != current_user.id:
        flash('Unauthorized access', 'error')
        return redirect(url_for('pets.dashboard'))
    
    if request.method == 'POST':
        try:
            diet_record.food_name = request.form.get('food_name')
            diet_record.food_type = request.form.get('food_type')
            diet_record.brand = request.form.get('brand')
            diet_record.quantity_grams = float(request.form.get('quantity_grams', 0))
            diet_record.calories_per_serving = float(request.form.get('calories_per_serving', 0)) if request.form.get('calories_per_serving') else None
            diet_record.protein_percent = float(request.form.get('protein_percent', 0)) if request.form.get('protein_percent') else None
            diet_record.fat_percent = float(request.form.get('fat_percent', 0)) if request.form.get('fat_percent') else None
            diet_record.fiber_percent = float(request.form.get('fiber_percent', 0)) if request.form.get('fiber_percent') else None
            diet_record.frequency = request.form.get('frequency')
            diet_record.meals_per_day = int(request.form.get('meals_per_day', 2))
            diet_record.is_main_food = request.form.get('is_main_food') == 'on'
            diet_record.is_supplement = request.form.get('is_supplement') == 'on'
            diet_record.notes = request.form.get('notes')
            diet_record.updated_at = datetime.utcnow()
            
            db.session.commit()
            flash(f'Diet record for {diet_record.food_name} updated successfully!', 'success')
            return redirect(url_for('diet.pet_diet', pet_id=pet.id))
        except Exception as e:
            db.session.rollback()
            flash(f'Error updating diet record: {str(e)}', 'error')
    
    return render_template('diet/edit_diet.html', diet_record=diet_record, pet=pet)


@diet_bp.route('/diet/<int:diet_id>/delete', methods=['POST'])
@login_required
def delete_diet(diet_id):
    diet_record = DietRecord.query.get_or_404(diet_id)
    pet = diet_record.pet
    
    if pet.owner_id != current_user.id:
        flash('Unauthorized access', 'error')
        return redirect(url_for('pets.dashboard'))
    
    food_name = diet_record.food_name
    db.session.delete(diet_record)
    db.session.commit()
    flash(f'Diet record for {food_name} deleted successfully!', 'success')
    return redirect(url_for('diet.pet_diet', pet_id=pet.id))


@diet_bp.route('/get-suggestions', methods=['POST'])
@login_required
def get_suggestions():
    """API endpoint to get diet suggestions based on pet details"""
    data = request.get_json()
    pet_id = data.get('pet_id')
    
    pet = Pet.query.get(pet_id)
    if not pet or pet.owner_id != current_user.id:
        return jsonify({'error': 'Pet not found'}), 404
    
    age_range = get_pet_age_range(pet)
    health_condition = get_pet_health_condition(pet)
    
    suggestion = DietSuggestion.query.filter_by(
        species=pet.species,
        age_range=age_range,
        health_condition=health_condition
    ).first()
    
    if not suggestion:
        suggestion = DietSuggestion.query.filter_by(
            species=pet.species,
            age_range=age_range,
            health_condition='Normal'
        ).first()
    
    if suggestion:
        return jsonify({
            'species': suggestion.species,
            'age_range': age_range,
            'health_condition': health_condition,
            'recommended_protein': suggestion.recommended_protein,
            'recommended_fat': suggestion.recommended_fat,
            'recommended_calories': suggestion.recommended_calories,
            'suggested_foods': suggestion.suggested_foods,
            'foods_to_avoid': suggestion.foods_to_avoid,
            'notes': suggestion.notes
        })
    
    return jsonify({'error': 'No suggestions found'}), 404
