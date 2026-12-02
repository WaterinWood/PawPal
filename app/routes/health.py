from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from app import db
from app.models.pet import Pet
from app.models.health import HealthRecord
from datetime import datetime

health_bp = Blueprint('health', __name__, url_prefix='/health')

@health_bp.route('/pet/<int:pet_id>')
@login_required
def pet_health(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    
    if pet.owner_id != current_user.id:
        flash('You do not have permission to view this pet!', 'error')
        return redirect(url_for('pets.dashboard'))
    
    records = HealthRecord.query.filter_by(pet_id=pet_id).order_by(HealthRecord.date.desc()).all()
    return render_template('health/pet_health.html', pet=pet, records=records)

@health_bp.route('/record/add/<int:pet_id>', methods=['GET', 'POST'])
@login_required
def add_health_record(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    
    if pet.owner_id != current_user.id:
        flash('You do not have permission to add records for this pet!', 'error')
        return redirect(url_for('pets.dashboard'))
    
    if request.method == 'POST':
        record_type = request.form.get('record_type')
        description = request.form.get('description')
        date = request.form.get('date')
        veterinarian = request.form.get('veterinarian')
        clinic_name = request.form.get('clinic_name')
        notes = request.form.get('notes')
        
        if not record_type or not date:
            flash('Record type and date are required!', 'error')
            return redirect(url_for('health.add_health_record', pet_id=pet_id))
        
        # Convert date string to datetime object
        try:
            date_obj = datetime.strptime(date, '%Y-%m-%d')
        except:
            date_obj = datetime.now()
        
        record = HealthRecord(
            pet_id=pet_id,
            record_type=record_type,
            description=description,
            date=date_obj,
            veterinarian=veterinarian,
            clinic_name=clinic_name,
            notes=notes
        )
        
        db.session.add(record)
        db.session.commit()
        
        flash(f'Health record added successfully!', 'success')
        return redirect(url_for('health.pet_health', pet_id=pet_id))
    
    return render_template('health/add_record.html', pet=pet)

@health_bp.route('/record/<int:record_id>/delete', methods=['POST'])
@login_required
def delete_health_record(record_id):
    record = HealthRecord.query.get_or_404(record_id)
    pet = record.pet
    
    if pet.owner_id != current_user.id:
        flash('You do not have permission to delete this record!', 'error')
        return redirect(url_for('pets.dashboard'))
    
    db.session.delete(record)
    db.session.commit()
    
    flash('Health record deleted successfully!', 'success')
    return redirect(url_for('health.pet_health', pet_id=pet.id))
