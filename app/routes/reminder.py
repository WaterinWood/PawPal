from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Pet, Reminder, Appointment, Medication, FeedingSchedule
from datetime import datetime, timedelta
from app.security import safe_back

reminder_bp = Blueprint('reminder', __name__, url_prefix='/reminder')

REMINDER_TYPES = [
    'appointment', 'medication', 'feeding', 'vaccination', 
    'diet', 'activity', 'grooming', 'custom'
]

PRIORITIES = ['low', 'normal', 'high', 'urgent']


def generate_auto_reminders():
    """Auto-generate reminders from scheduled items"""
    from app.models import User
    
    users = User.query.all()
    today = datetime.utcnow().date()
    
    for user in users:
        # Generate appointment reminders (1 day before)
        upcoming_appointments = Appointment.query.filter(
            Appointment.pet.has(owner_id=user.id),
            Appointment.date >= datetime.utcnow() + timedelta(days=1),
            Appointment.date < datetime.utcnow() + timedelta(days=1.1)
        ).all()
        
        for apt in upcoming_appointments:
            # Check if reminder already exists
            reminder_date = (apt.date - timedelta(days=1)).date()
            existing = Reminder.query.filter_by(
                user_id=user.id,
                reminder_type='appointment',
                related_id=apt.id,
                reminder_date=reminder_date
            ).first()
            
            if not existing:
                reminder = Reminder(
                    user_id=user.id,
                    pet_id=apt.pet_id,
                    reminder_type='appointment',
                    title=f'Upcoming appointment for {apt.pet.name}',
                    description=f'Appointment: {apt.title} at {apt.date}',
                    reminder_date=reminder_date,
                    related_id=apt.id,
                    priority='high'
                )
                db.session.add(reminder)
        
        # Generate medication reminders (1 day before medication ends)
        ending_medications = Medication.query.filter(
            Medication.pet.has(owner_id=user.id),
            Medication.end_date == today + timedelta(days=1)
        ).all()
        
        for med in ending_medications:
            existing = Reminder.query.filter_by(
                user_id=user.id,
                reminder_type='medication',
                related_id=med.id,
                reminder_date=today + timedelta(days=1)
            ).first()
            
            if not existing:
                reminder = Reminder(
                    user_id=user.id,
                    pet_id=med.pet_id,
                    reminder_type='medication',
                    title=f'{med.name} ending soon for {med.pet.name}',
                    description=f'Medication course ends on {med.end_date}',
                    reminder_date=today + timedelta(days=1),
                    related_id=med.id,
                    priority='high'
                )
                db.session.add(reminder)
    
    db.session.commit()


@reminder_bp.before_request
def before_request():
    """Generate auto-reminders on first request"""
    if not hasattr(before_request, 'generated'):
        generate_auto_reminders()
        before_request.generated = True


@reminder_bp.route('/notifications', methods=['GET'])
@login_required
def notifications():
    """View all reminders/notifications for current user"""
    page = request.args.get('page', 1, type=int)
    filter_type = request.args.get('type', 'all')
    
    query = Reminder.query.filter_by(user_id=current_user.id)
    
    if filter_type != 'all':
        if filter_type == 'pending':
            query = query.filter_by(is_completed=False)
        elif filter_type == 'completed':
            query = query.filter_by(is_completed=True)
        elif filter_type == 'overdue':
            today = datetime.utcnow().date()
            query = query.filter(
                Reminder.reminder_date < today,
                Reminder.is_completed == False
            )
    
    reminders = query.order_by(Reminder.reminder_date).paginate(page=page, per_page=15)
    
    # Count unread reminders
    unread_count = Reminder.query.filter_by(user_id=current_user.id, is_read=False).count()
    
    return render_template('reminder/notifications.html', 
                         reminders=reminders,
                         unread_count=unread_count,
                         filter_type=filter_type)


@reminder_bp.route('/create-reminder/<int:pet_id>', methods=['GET', 'POST'])
@login_required
def create_reminder(pet_id):
    """Create a custom reminder"""
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Unauthorized access', 'error')
        return redirect(url_for('pets.dashboard'))
    
    if request.method == 'POST':
        try:
            reminder_date = datetime.strptime(request.form.get('reminder_date'), '%Y-%m-%d').date()
            reminder_time = None
            if request.form.get('reminder_time'):
                reminder_time = datetime.strptime(request.form.get('reminder_time'), '%H:%M').time()
            
            reminder = Reminder(
                user_id=current_user.id,
                pet_id=pet_id,
                reminder_type=request.form.get('reminder_type'),
                title=request.form.get('title'),
                description=request.form.get('description'),
                reminder_date=reminder_date,
                reminder_time=reminder_time,
                priority=request.form.get('priority', 'normal'),
                notes=request.form.get('notes')
            )
            
            db.session.add(reminder)
            db.session.commit()
            flash(f'Reminder "{reminder.title}" created successfully!', 'success')
            return redirect(url_for('reminder.notifications'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error creating reminder: {str(e)}', 'error')
    
    return render_template('reminder/create_reminder.html',
                         pet=pet,
                         reminder_types=REMINDER_TYPES,
                         priorities=PRIORITIES)


@reminder_bp.route('/reminder/<int:reminder_id>/mark-read', methods=['POST'])
@login_required
def mark_as_read(reminder_id):
    """Mark reminder as read"""
    reminder = Reminder.query.get_or_404(reminder_id)
    
    if reminder.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    reminder.is_read = True
    db.session.commit()
    
    return jsonify({'status': 'success'})


@reminder_bp.route('/reminder/<int:reminder_id>/complete', methods=['POST'])
@login_required
def complete_reminder(reminder_id):
    """Mark reminder as completed"""
    reminder = Reminder.query.get_or_404(reminder_id)
    
    if reminder.user_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    reminder.is_completed = True
    db.session.commit()
    
    flash('Reminder marked as completed!', 'success')
    return redirect(safe_back(url_for('reminder.notifications')))


@reminder_bp.route('/reminder/<int:reminder_id>/delete', methods=['POST'])
@login_required
def delete_reminder(reminder_id):
    """Delete a reminder"""
    reminder = Reminder.query.get_or_404(reminder_id)
    
    if reminder.user_id != current_user.id:
        flash('Unauthorized access', 'error')
        return redirect(url_for('pets.dashboard'))
    
    title = reminder.title
    db.session.delete(reminder)
    db.session.commit()
    
    flash(f'Reminder "{title}" deleted successfully!', 'success')
    return redirect(safe_back(url_for('reminder.notifications')))


@reminder_bp.route('/upcoming', methods=['GET'])
@login_required
def upcoming_reminders():
    """Get upcoming reminders for dashboard"""
    today = datetime.utcnow().date()
    
    reminders = Reminder.query.filter(
        Reminder.user_id == current_user.id,
        Reminder.reminder_date >= today,
        Reminder.is_completed == False
    ).order_by(Reminder.reminder_date).limit(5).all()
    
    if request.args.get('format') == 'json':
        return jsonify([{'id': r.id, 'title': r.title, 'date': r.reminder_date.isoformat(), 'pet': r.pet.name}
                        for r in reminders])
    return redirect(url_for('reminder.notifications'))


@reminder_bp.route('/api/pending-count', methods=['GET'])
@login_required
def pending_count():
    """Get count of pending reminders"""
    today = datetime.utcnow().date()
    
    pending = Reminder.query.filter(
        Reminder.user_id == current_user.id,
        Reminder.reminder_date >= today,
        Reminder.is_completed == False
    ).count()
    
    overdue = Reminder.query.filter(
        Reminder.user_id == current_user.id,
        Reminder.reminder_date < today,
        Reminder.is_completed == False
    ).count()
    
    unread = Reminder.query.filter(
        Reminder.user_id == current_user.id,
        Reminder.is_read == False
    ).count()
    
    return jsonify({
        'pending': pending,
        'overdue': overdue,
        'unread': unread,
        'total': pending + overdue
    })
