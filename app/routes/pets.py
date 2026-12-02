from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app import db
from app.models.pet import Pet
from app.models.medication import FeedingSchedule
from datetime import datetime
from flask_babel import gettext as _t
import os
from werkzeug.utils import secure_filename
from PIL import Image

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'app', 'static', 'uploads', 'pets')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB

# Create upload folder if it doesn't exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def save_pet_photo(file, pet_id):
    """Save and optimize pet photo"""
    if file and allowed_file(file.filename):
        # Check file size
        file.seek(0, os.SEEK_END)
        file_size = file.tell()
        file.seek(0)
        
        if file_size > MAX_FILE_SIZE:
            flash(f'File too large. Maximum size is {MAX_FILE_SIZE / 1024 / 1024}MB', 'error')
            return None
        
        filename = secure_filename(f"pet_{pet_id}_{int(datetime.now().timestamp())}.jpg")
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        
        try:
            # Open and optimize image
            img = Image.open(file)
            img.thumbnail((800, 800))
            img.save(filepath, 'JPEG', quality=85)
            return filename
        except Exception as e:
            flash(f'Error uploading photo: {str(e)}', 'error')
            return None
    
    return None

pets_bp = Blueprint('pets', __name__, url_prefix='/pets')

@pets_bp.route('/')
@pets_bp.route('/dashboard')
@login_required
def dashboard():
    from app.services import care_engine as ce
    pets = Pet.query.filter_by(owner_id=current_user.id).order_by(Pet.id).all()
    cards = [{'pet': p, 'well': ce.wellness(p), 'human_age': ce.human_age(p), 'stage': ce.life_stage(p),
              'allergies': ce.allergies_for(p)} for p in pets]
    return render_template('pets/dashboard.html', cards=cards, pets=pets)

@pets_bp.route('/create', methods=['GET', 'POST'])
@login_required
def create_pet():
    if request.method == 'POST':
        name = request.form.get('name')
        species = request.form.get('species')
        breed = request.form.get('breed')
        age = request.form.get('age')
        weight = request.form.get('weight')
        birthdate = request.form.get('birthdate')
        microchip_id = request.form.get('microchip_id')
        notes = request.form.get('notes')
        
        if not name or not species:
            flash(_t('Pet name and species are required!'), 'error')
            return redirect(url_for('pets.create_pet'))
        
        # Convert birthdate string to date object if provided
        birthdate_obj = None
        if birthdate:
            try:
                birthdate_obj = datetime.strptime(birthdate, '%Y-%m-%d').date()
            except:
                birthdate_obj = None
        
        pet = Pet(
            name=name,
            species=species,
            breed=breed,
            age=float(age) if age else None,
            weight=float(weight) if weight else None,
            birthdate=birthdate_obj,
            microchip_id=(microchip_id or '').strip() or None,
            notes=notes,
            sex=request.form.get('sex') or None,
            size=request.form.get('size') if species == 'Dog' and request.form.get('size') else None,
            owner_id=current_user.id
        )
        pet.ensure_token()
        pet.ensure_sitter_token()
        
        db.session.add(pet)
        db.session.flush()  # Flush to get the pet ID
        
        # Handle photo upload
        if 'photo' in request.files:
            file = request.files['photo']
            if file and file.filename:
                photo_filename = save_pet_photo(file, pet.id)
                if photo_filename:
                    pet.photo_filename = photo_filename
        
        db.session.commit()
        
        flash(_t('Welcome to the family, %(name)s! 🎉 Add a meal plan below and it will show up on your Today list.', name=name), 'success')
        return redirect(url_for('care.hub', pet_id=pet.id, tab='routine'))
    
    return render_template('pets/create_pet.html')

@pets_bp.route('/<int:pet_id>')
@login_required
def view_pet(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    
    if pet.owner_id != current_user.id:
        flash('You do not have permission to view this pet!', 'error')
        return redirect(url_for('pets.dashboard'))
    
    return redirect(url_for('care.hub', pet_id=pet.id))

@pets_bp.route('/<int:pet_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_pet(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    
    if pet.owner_id != current_user.id:
        flash('You do not have permission to edit this pet!', 'error')
        return redirect(url_for('pets.dashboard'))
    
    if request.method == 'POST':
        pet.name = request.form.get('name')
        pet.species = request.form.get('species')
        pet.breed = request.form.get('breed')
        pet.age = float(request.form.get('age')) if request.form.get('age') else None
        pet.weight = float(request.form.get('weight')) if request.form.get('weight') else None
        pet.notes = request.form.get('notes')
        
        # Handle photo upload
        if 'photo' in request.files:
            file = request.files['photo']
            if file and file.filename:
                # Delete old photo if exists
                if pet.photo_filename:
                    old_filepath = os.path.join(UPLOAD_FOLDER, pet.photo_filename)
                    if os.path.exists(old_filepath):
                        os.remove(old_filepath)
                
                photo_filename = save_pet_photo(file, pet.id)
                if photo_filename:
                    pet.photo_filename = photo_filename
        
        db.session.commit()
        flash(_t('%(name)s updated.', name=pet.name), 'success')
        return redirect(url_for('care.hub', pet_id=pet.id))
    
    return render_template('pets/edit_pet.html', pet=pet)

@pets_bp.route('/<int:pet_id>/delete', methods=['POST'])
@login_required
def delete_pet(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    
    if pet.owner_id != current_user.id:
        flash('You do not have permission to delete this pet!', 'error')
        return redirect(url_for('pets.dashboard'))
    
    pet_name = pet.name
    db.session.delete(pet)
    db.session.commit()
    
    flash(_t('%(name)s deleted.', name=pet_name), 'success')
    return redirect(url_for('pets.dashboard'))
