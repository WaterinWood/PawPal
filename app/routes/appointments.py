from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app import db
from app.models.pet import Pet
from app.models.appointment import Appointment
from datetime import datetime

appointments_bp = Blueprint('appointments', __name__, url_prefix='/appointments')

# Sample clinics data (same as in services.py)
SAMPLE_CLINICS = [
    {
        'id': 1,
        'name': 'Downtown Pet Clinic',
        'address': '123 Main Street',
        'phone': '(555) 123-4567',
        'email': 'info@downtownpetclinic.com'
    },
    {
        'id': 2,
        'name': 'Westside Animal Hospital',
        'address': '456 Oak Avenue',
        'phone': '(555) 234-5678',
        'email': 'contact@westsideah.com'
    },
    {
        'id': 3,
        'name': 'Eastside Emergency Vet',
        'address': '789 Elm Street',
        'phone': '(555) 345-6789',
        'email': 'emergency@eastside-vet.com'
    },
    {
        'id': 4,
        'name': 'North Park Veterinary Center',
        'address': '321 Park Road',
        'phone': '(555) 456-7890',
        'email': 'info@northparkvet.com'
    },
    {
        'id': 5,
        'name': 'South Animal Care Clinic',
        'address': '654 Beach Boulevard',
        'phone': '(555) 567-8901',
        'email': 'care@southanimal.com'
    }
]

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
    
    return render_template('appointments/add_appointment.html', pet=pet, clinics=SAMPLE_CLINICS)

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
    
    return render_template('appointments/edit_appointment.html', appointment=appointment, pet=pet, clinics=SAMPLE_CLINICS)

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

@appointments_bp.route('/api/clinic/<int:clinic_id>', methods=['GET'])
@login_required
def get_clinic(clinic_id):
    """Get clinic details by ID"""
    clinic = next((c for c in SAMPLE_CLINICS if c['id'] == clinic_id), None)
    if clinic:
        return jsonify(clinic)
    return jsonify({'error': 'Clinic not found'}), 404