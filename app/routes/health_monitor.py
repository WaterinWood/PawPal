from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash
from flask_login import login_required, current_user
from app.models.pet import Pet
from app.models.health_insight import HealthInsight
from app.services.health_analyzer import analyze_pet_health
from app import db

health_monitor_bp = Blueprint('health_monitor', __name__, url_prefix='/health-monitor')

@health_monitor_bp.route('/')
@login_required
def dashboard():
    """Main health monitoring dashboard"""
    user_pets = Pet.query.filter_by(owner_id=current_user.id).all()
    
    # Gather insights for all pets
    all_insights = HealthInsight.query.filter(
        HealthInsight.pet_id.in_([p.id for p in user_pets])
    ).order_by(HealthInsight.severity.desc(), HealthInsight.created_at.desc()).all()
    
    # Separate by severity
    critical_insights = [i for i in all_insights if i.severity == 'critical']
    warning_insights = [i for i in all_insights if i.severity == 'warning']
    info_insights = [i for i in all_insights if i.severity == 'info']
    
    stats = {
        'total_insights': len(all_insights),
        'critical': len(critical_insights),
        'warnings': len(warning_insights),
        'info': len(info_insights),
        'pets_analyzed': len(user_pets)
    }
    
    return render_template('health/monitor_dashboard.html',
                         pets=user_pets,
                         insights=all_insights,
                         critical_insights=critical_insights,
                         warning_insights=warning_insights,
                         info_insights=info_insights,
                         stats=stats)

@health_monitor_bp.route('/pet/<int:pet_id>')
@login_required
def pet_health_monitor(pet_id):
    """Detailed health monitoring for a specific pet"""
    pet = Pet.query.get_or_404(pet_id)
    
    if pet.owner_id != current_user.id:
        flash('You do not have permission to view this pet\'s health data!', 'error')
        return redirect(url_for('health_monitor.dashboard'))
    
    # Get insights for this pet
    insights = HealthInsight.query.filter_by(pet_id=pet_id).order_by(
        HealthInsight.severity.desc(),
        HealthInsight.created_at.desc()
    ).all()
    
    return render_template('health/pet_health_monitor.html',
                         pet=pet,
                         insights=insights)

@health_monitor_bp.route('/analyze/<int:pet_id>', methods=['POST'])
@login_required
def analyze_pet(pet_id):
    """Trigger health analysis for a pet"""
    pet = Pet.query.get_or_404(pet_id)
    
    if pet.owner_id != current_user.id:
        return jsonify({'error': 'Permission denied'}), 403
    
    try:
        insights = analyze_pet_health(pet_id)
        flash(f'Health analysis completed. Found {len(insights)} insights.', 'success')
        return redirect(url_for('health_monitor.pet_health_monitor', pet_id=pet_id))
    except Exception as e:
        flash(f'Error analyzing pet health: {str(e)}', 'error')
        return redirect(url_for('health_monitor.pet_health_monitor', pet_id=pet_id))

@health_monitor_bp.route('/insight/<int:insight_id>/read', methods=['POST'])
@login_required
def mark_insight_read(insight_id):
    """Mark an insight as read"""
    insight = HealthInsight.query.get_or_404(insight_id)
    pet = insight.pet
    
    if pet.owner_id != current_user.id:
        return jsonify({'error': 'Permission denied'}), 403
    
    insight.is_read = True
    db.session.commit()
    
    return jsonify({'status': 'success'})

@health_monitor_bp.route('/insight/<int:insight_id>/resolve', methods=['POST'])
@login_required
def resolve_insight(insight_id):
    """Mark an insight as resolved"""
    insight = HealthInsight.query.get_or_404(insight_id)
    pet = insight.pet
    
    if pet.owner_id != current_user.id:
        return jsonify({'error': 'Permission denied'}), 403
    
    insight.is_resolved = True
    insight.resolved_at = db.func.now()
    db.session.commit()
    
    return jsonify({'status': 'success'})

@health_monitor_bp.route('/api/pet/<int:pet_id>/health-summary')
@login_required
def get_health_summary(pet_id):
    """Get health summary for a pet (API endpoint)"""
    pet = Pet.query.get_or_404(pet_id)
    
    if pet.owner_id != current_user.id:
        return jsonify({'error': 'Permission denied'}), 403
    
    insights = HealthInsight.query.filter_by(pet_id=pet_id).all()
    
    summary = {
        'pet_name': pet.name,
        'total_insights': len(insights),
        'critical_count': len([i for i in insights if i.severity == 'critical']),
        'warning_count': len([i for i in insights if i.severity == 'warning']),
        'info_count': len([i for i in insights if i.severity == 'info']),
        'recent_insights': [
            {
                'id': i.id,
                'title': i.title,
                'severity': i.severity,
                'type': i.insight_type
            }
            for i in insights[:5]
        ]
    }
    
    return jsonify(summary)
