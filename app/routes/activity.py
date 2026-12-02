from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app import db
from app.models import Pet, PetActivity, ActivityGoal
from datetime import datetime, timedelta

activity_bp = Blueprint('activity', __name__, url_prefix='/activity')

ACTIVITY_TYPES = [
    'Walk', 'Run', 'Play', 'Exercise', 'Training', 'Swimming', 
    'Fetch', 'Socializing', 'Grooming', 'Sleep', 'Nap', 'Eating', 
    'Rest', 'Vet Visit', 'Indoor Play'
]

MOODS = ['Happy', 'Energetic', 'Calm', 'Sleepy', 'Playful', 'Lazy', 'Anxious', 'Normal']
INTENSITIES = ['Light', 'Moderate', 'Vigorous']


@activity_bp.route('/pet/<int:pet_id>/activities', methods=['GET'])
@login_required
def pet_activities(pet_id):
    """View all activities for a pet"""
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Unauthorized access', 'error')
        return redirect(url_for('pets.dashboard'))
    
    page = request.args.get('page', 1, type=int)
    activities = PetActivity.query.filter_by(pet_id=pet_id).order_by(
        PetActivity.activity_date.desc()
    ).paginate(page=page, per_page=10)
    
    # Calculate activity statistics
    week_ago = datetime.utcnow().date() - timedelta(days=7)
    recent_activities = PetActivity.query.filter(
        PetActivity.pet_id == pet_id,
        PetActivity.activity_date >= week_ago
    ).all()
    
    stats = {
        'total_activities': len(recent_activities),
        'total_exercise_minutes': sum(
            a.duration_minutes for a in recent_activities 
            if a.activity_type in ['Walk', 'Run', 'Exercise', 'Play', 'Fetch'] 
            and a.duration_minutes
        ),
        'total_distance_km': sum(
            a.distance_km for a in recent_activities 
            if a.distance_km
        ),
    }
    
    # Get activity goals
    goals = ActivityGoal.query.filter_by(pet_id=pet_id, is_active=True).all()
    
    return render_template('activity/pet_activities.html', 
                         pet=pet, 
                         activities=activities,
                         stats=stats,
                         goals=goals)


@activity_bp.route('/pet/<int:pet_id>/log-activity', methods=['GET', 'POST'])
@login_required
def log_activity(pet_id):
    """Log a new activity for a pet"""
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Unauthorized access', 'error')
        return redirect(url_for('pets.dashboard'))
    
    if request.method == 'POST':
        try:
            activity_date = datetime.strptime(request.form.get('activity_date'), '%Y-%m-%d').date()
            
            activity = PetActivity(
                pet_id=pet_id,
                activity_type=request.form.get('activity_type'),
                title=request.form.get('title'),
                activity_date=activity_date,
                location=request.form.get('location'),
                mood=request.form.get('mood'),
                intensity=request.form.get('intensity'),
                distance_km=float(request.form.get('distance_km', 0)) if request.form.get('distance_km') else None,
                duration_minutes=int(request.form.get('duration_minutes', 0)) if request.form.get('duration_minutes') else None,
                energy_level=int(request.form.get('energy_level', 5)) if request.form.get('energy_level') else None,
                appetite_level=int(request.form.get('appetite_level', 5)) if request.form.get('appetite_level') else None,
                behavior_notes=request.form.get('behavior_notes'),
                tags=request.form.get('tags'),
                notes=request.form.get('notes')
            )
            
            db.session.add(activity)
            db.session.commit()
            flash(f'Activity "{activity.title}" logged successfully!', 'success')
            return redirect(url_for('activity.pet_activities', pet_id=pet_id))
        except Exception as e:
            db.session.rollback()
            flash(f'Error logging activity: {str(e)}', 'error')
    
    today = datetime.utcnow().date()
    return render_template('activity/log_activity.html', 
                         pet=pet,
                         today=today,
                         activity_types=ACTIVITY_TYPES,
                         moods=MOODS,
                         intensities=INTENSITIES)


@activity_bp.route('/activity/<int:activity_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_activity(activity_id):
    """Edit an activity"""
    activity = PetActivity.query.get_or_404(activity_id)
    pet = activity.pet
    
    if pet.owner_id != current_user.id:
        flash('Unauthorized access', 'error')
        return redirect(url_for('pets.dashboard'))
    
    if request.method == 'POST':
        try:
            activity_date = datetime.strptime(request.form.get('activity_date'), '%Y-%m-%d').date()
            
            activity.activity_type = request.form.get('activity_type')
            activity.title = request.form.get('title')
            activity.activity_date = activity_date
            activity.location = request.form.get('location')
            activity.mood = request.form.get('mood')
            activity.intensity = request.form.get('intensity')
            activity.distance_km = float(request.form.get('distance_km', 0)) if request.form.get('distance_km') else None
            activity.duration_minutes = int(request.form.get('duration_minutes', 0)) if request.form.get('duration_minutes') else None
            activity.energy_level = int(request.form.get('energy_level', 5)) if request.form.get('energy_level') else None
            activity.appetite_level = int(request.form.get('appetite_level', 5)) if request.form.get('appetite_level') else None
            activity.behavior_notes = request.form.get('behavior_notes')
            activity.tags = request.form.get('tags')
            activity.notes = request.form.get('notes')
            activity.updated_at = datetime.utcnow()
            
            db.session.commit()
            flash(f'Activity "{activity.title}" updated successfully!', 'success')
            return redirect(url_for('activity.pet_activities', pet_id=pet.id))
        except Exception as e:
            db.session.rollback()
            flash(f'Error updating activity: {str(e)}', 'error')
    
    return render_template('activity/edit_activity.html', 
                         activity=activity,
                         pet=pet,
                         activity_types=ACTIVITY_TYPES,
                         moods=MOODS,
                         intensities=INTENSITIES)


@activity_bp.route('/activity/<int:activity_id>/delete', methods=['POST'])
@login_required
def delete_activity(activity_id):
    """Delete an activity"""
    activity = PetActivity.query.get_or_404(activity_id)
    pet = activity.pet
    
    if pet.owner_id != current_user.id:
        flash('Unauthorized access', 'error')
        return redirect(url_for('pets.dashboard'))
    
    title = activity.title
    db.session.delete(activity)
    db.session.commit()
    flash(f'Activity "{title}" deleted successfully!', 'success')
    return redirect(url_for('activity.pet_activities', pet_id=pet.id))


@activity_bp.route('/pet/<int:pet_id>/goals', methods=['GET'])
@login_required
def activity_goals(pet_id):
    """View and manage activity goals"""
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Unauthorized access', 'error')
        return redirect(url_for('pets.dashboard'))
    
    goals = ActivityGoal.query.filter_by(pet_id=pet_id, is_active=True).all()
    
    # Calculate progress for each goal
    for goal in goals:
        week_ago = datetime.utcnow().date() - timedelta(days=7)
        activities = PetActivity.query.filter(
            PetActivity.pet_id == pet_id,
            PetActivity.activity_date >= week_ago
        ).all()
        
        # Calculate progress based on goal type
        if 'walk' in goal.goal_type.lower():
            goal.current_progress = sum(
                a.duration_minutes for a in activities 
                if a.activity_type == 'Walk' and a.duration_minutes
            )
        elif 'distance' in goal.goal_type.lower():
            goal.current_progress = sum(
                a.distance_km for a in activities 
                if a.distance_km
            )
        elif 'exercise' in goal.goal_type.lower():
            goal.current_progress = sum(
                a.duration_minutes for a in activities 
                if a.activity_type in ['Walk', 'Run', 'Exercise', 'Play'] and a.duration_minutes
            )
    
    return render_template('activity/activity_goals.html', pet=pet, goals=goals)


@activity_bp.route('/pet/<int:pet_id>/set-goal', methods=['GET', 'POST'])
@login_required
def set_goal(pet_id):
    """Set an activity goal"""
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        flash('Unauthorized access', 'error')
        return redirect(url_for('pets.dashboard'))
    
    if request.method == 'POST':
        try:
            goal = ActivityGoal(
                pet_id=pet_id,
                goal_type=request.form.get('goal_type'),
                target_value=float(request.form.get('target_value')),
                unit=request.form.get('unit'),
                notes=request.form.get('notes')
            )
            db.session.add(goal)
            db.session.commit()
            flash(f'Goal "{goal.goal_type}" created successfully!', 'success')
            return redirect(url_for('activity.activity_goals', pet_id=pet_id))
        except Exception as e:
            db.session.rollback()
            flash(f'Error creating goal: {str(e)}', 'error')
    
    return render_template('activity/set_goal.html', pet=pet)


@activity_bp.route('/goal/<int:goal_id>/delete', methods=['POST'])
@login_required
def delete_goal(goal_id):
    """Delete an activity goal"""
    goal = ActivityGoal.query.get_or_404(goal_id)
    pet = goal.pet
    
    if pet.owner_id != current_user.id:
        flash('Unauthorized access', 'error')
        return redirect(url_for('pets.dashboard'))
    
    goal_type = goal.goal_type
    goal.is_active = False
    db.session.commit()
    flash(f'Goal "{goal_type}" archived successfully!', 'success')
    return redirect(url_for('activity.activity_goals', pet_id=pet.id))


@activity_bp.route('/api/activity-summary/<int:pet_id>', methods=['GET'])
@login_required
def get_activity_summary(pet_id):
    """Get activity summary for a pet"""
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    days = request.args.get('days', 7, type=int)
    date_from = datetime.utcnow().date() - timedelta(days=days)
    
    activities = PetActivity.query.filter(
        PetActivity.pet_id == pet_id,
        PetActivity.activity_date >= date_from
    ).all()
    
    # Group by activity type
    activity_summary = {}
    for activity in activities:
        key = activity.activity_type
        if key not in activity_summary:
            activity_summary[key] = {
                'count': 0,
                'total_duration': 0,
                'total_distance': 0
            }
        activity_summary[key]['count'] += 1
        if activity.duration_minutes:
            activity_summary[key]['total_duration'] += activity.duration_minutes
        if activity.distance_km:
            activity_summary[key]['total_distance'] += activity.distance_km
    
    return jsonify(activity_summary)
