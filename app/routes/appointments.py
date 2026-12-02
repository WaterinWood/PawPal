from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app import db
from app.models.pet import Pet
from app.models.appointment import Appointment
from datetime import datetime
from app.services.vet_finder import known_clinics

appointments_bp = Blueprint('appointments', __name__, url_prefix='/appointments')


@appointments_bp.route('/pet/<int:pet_id>')
@login_required
def pet_appointments(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    
    if pet.owner_id != current_user.id:
        flash('You do not have permission to view this pet!', 'error')
        return redirect(url_for('pets.dashboard'))
    
    appointments = Appointment.query.filter_by(pet_id=pet_id).order_by(Appointment.date).all()
    return render_template('appointments/pet_appointments.html', pet=pet, appointments=appointments)

@appointments_bp.route('/add/<int:pet_id>', methods=['GET', 'POST'])
@login_required
def add_appointment(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    
    if pet.owner_id != current_user.id:
        flash('You do not have permission to add appointments for this pet!', 'error')
        return redirect(url_for('pets.dashboard'))
    
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        date = request.form.get('date')
        duration = request.form.get('duration')
        appointment_type = request.form.get('appointment_type')
        veterinarian = request.form.get('veterinarian')
        clinic_name = request.form.get('clinic_name')
        clinic_phone = request.form.get('clinic_phone')
        clinic_address = request.form.get('clinic_address')
        notes = request.form.get('notes')
        
        if not title or not date:
            flash('Title and date are required!', 'error')
            return redirect(url_for('appointments.add_appointment', pet_id=pet_id))
        
        # Convert datetime string to datetime object
        try:
            date_obj = datetime.strptime(date, '%Y-%m-%dT%H:%M')
        except:
            date_obj = datetime.now()
        
        appointment = Appointment(
            pet_id=pet_id,
            title=title,
            description=description,
            date=date_obj,
            duration=int(duration) if duration else None,
            appointment_type=appointment_type,
            veterinarian=veterinarian,
            clinic_name=clinic_name,
            clinic_phone=clinic_phone,
            clinic_address=clinic_address,
            notes=notes
        )
        
        db.session.add(appointment)
        db.session.commit()
        
        flash(f'Appointment added successfully!', 'success')
        return redirect(url_for('appointments.pet_appointments', pet_id=pet_id))
    
    # Fields can arrive pre-filled from the clinic finder's "Book" button
    prefill = {k: (request.args.get(k) or '')[:200] for k in ('clinic_name', 'clinic_phone', 'clinic_address')}
    return render_template('appointments/add_appointment.html', pet=pet,
                           clinics=known_clinics(current_user.id), prefill=prefill)

@appointments_bp.route('/<int:appointment_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_appointment(appointment_id):
    appointment = Appointment.query.get_or_404(appointment_id)
    pet = appointment.pet
    
    if pet.owner_id != current_user.id:
        flash('You do not have permission to edit this appointment!', 'error')
        return redirect(url_for('pets.dashboard'))
    
    if request.method == 'POST':
        appointment.title = request.form.get('title')
        appointment.description = request.form.get('description')
        date = request.form.get('date')
        appointment.duration = int(request.form.get('duration')) if request.form.get('duration') else None
        appointment.appointment_type = request.form.get('appointment_type')
        appointment.veterinarian = request.form.get('veterinarian')
        appointment.clinic_name = request.form.get('clinic_name')
        appointment.clinic_phone = request.form.get('clinic_phone')
        appointment.clinic_address = request.form.get('clinic_address')
        appointment.status = request.form.get('status')
        appointment.notes = request.form.get('notes')
        
        # Convert datetime string to datetime object
        try:
            appointment.date = datetime.strptime(date, '%Y-%m-%dT%H:%M')
        except:
            pass
        
        db.session.commit()
        flash('Appointment updated successfully!', 'success')
        return redirect(url_for('appointments.pet_appointments', pet_id=pet.id))
    
    return render_template('appointments/edit_appointment.html', appointment=appointment, pet=pet,
                           clinics=known_clinics(current_user.id))

@appointments_bp.route('/<int:appointment_id>/delete', methods=['POST'])
@login_required
def delete_appointment(appointment_id):
    appointment = Appointment.query.get_or_404(appointment_id)
    pet = appointment.pet
    
    if pet.owner_id != current_user.id:
        flash('You do not have permission to delete this appointment!', 'error')
        return redirect(url_for('pets.dashboard'))
    
    db.session.delete(appointment)
    db.session.commit()
    
    flash('Appointment deleted successfully!', 'success')
    return redirect(url_for('appointments.pet_appointments', pet_id=pet.id))
