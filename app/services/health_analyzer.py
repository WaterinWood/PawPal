"""
AI-driven health monitoring and analysis service
Analyzes pet health patterns and generates insights
"""

from app.models.pet import Pet
from app.models.health import HealthRecord
from app.models.medication import Medication, FeedingSchedule
from app.models.activity import PetActivity
from app.models.health_insight import HealthInsight
from app import db
from datetime import datetime, timedelta
from statistics import mean, stdev
import json

class HealthAnalyzer:
    """Analyzes pet health data and generates AI-driven insights"""
    
    def __init__(self, pet_id):
        self.pet = Pet.query.get(pet_id)
        self.insights = []
        
    def analyze_all(self):
        """Run comprehensive health analysis"""
        if not self.pet:
            return []
            
        # Clear old insights for fresh analysis
        self.insights = []
        
        # Run various analyses
        self._analyze_temperature_trends()
        self._analyze_weight_changes()
        self._analyze_medication_compliance()
        self._analyze_activity_levels()
        self._analyze_health_patterns()
        self._generate_health_recommendations()
        
        return self.insights
    
    def _analyze_temperature_trends(self):
        """Analyze temperature patterns for fever or abnormalities"""
        health_records = HealthRecord.query.filter_by(
            pet_id=self.pet.id
        ).order_by(HealthRecord.date.desc()).limit(30).all()
        
        if not health_records or not any(r.temperature for r in health_records):
            return
        
        temps = [r.temperature for r in health_records if r.temperature]
        normal_range = (37.5, 39.0)  # Typical pet temperature range in Celsius
        
        # Check for consistent fever
        high_temps = [t for t in temps if t > normal_range[1]]
        if len(high_temps) >= 3:
            avg_temp = mean(high_temps)
            self._add_insight(
                insight_type='alert',
                severity='warning',
                title='Elevated Temperature Detected',
                description=f'Average temperature of {avg_temp:.1f}°C detected in recent records. This may indicate fever or infection.',
                recommendation='Monitor temperature closely. If temperature persists above 39.5°C, consult a veterinarian.',
                analysis_data={'recent_temps': temps[:5], 'high_count': len(high_temps)}
            )
        
        # Check for low temperature
        low_temps = [t for t in temps if t < normal_range[0]]
        if len(low_temps) >= 2:
            self._add_insight(
                insight_type='alert',
                severity='warning',
                title='Low Temperature Detected',
                description=f'Temperature readings below normal range detected.',
                recommendation='Monitor your pet and keep them warm. Consult vet if condition persists.',
                analysis_data={'low_temp_count': len(low_temps)}
            )
    
    def _analyze_weight_changes(self):
        """Analyze weight trends for abnormal gain/loss"""
        health_records = HealthRecord.query.filter_by(
            pet_id=self.pet.id
        ).order_by(HealthRecord.date).all()
        
        weights = [(r.date, r.weight) for r in health_records if r.weight]
        
        if len(weights) < 2:
            return
        
        # Get recent weight trend (last 3 months)
        three_months_ago = datetime.now() - timedelta(days=90)
        recent_weights = [(d, w) for d, w in weights if d >= three_months_ago]
        
        if len(recent_weights) >= 2:
            first_weight = recent_weights[0][1]
            last_weight = recent_weights[-1][1]
            weight_change = last_weight - first_weight
            percent_change = (weight_change / first_weight * 100) if first_weight else 0
            
            # Alert for significant weight loss
            if weight_change < -0.5 and percent_change < -10:
                self._add_insight(
                    insight_type='alert',
                    severity='warning',
                    title='Significant Weight Loss',
                    description=f'Weight loss of {abs(weight_change):.1f}kg ({abs(percent_change):.1f}%) detected over the last 90 days.',
                    recommendation='Weight loss may indicate health issues. Schedule a vet checkup and review diet and activity levels.',
                    analysis_data={'weight_change': weight_change, 'percent_change': percent_change}
                )
            
            # Alert for rapid weight gain
            if weight_change > 1.0 and percent_change > 15:
                self._add_insight(
                    insight_type='alert',
                    severity='warning',
                    title='Significant Weight Gain',
                    description=f'Weight gain of {weight_change:.1f}kg ({percent_change:.1f}%) detected over the last 90 days.',
                    recommendation='Weight gain may lead to health issues. Review diet portions and increase activity.',
                    analysis_data={'weight_change': weight_change, 'percent_change': percent_change}
                )
    
    def _analyze_medication_compliance(self):
        """Analyze medication usage patterns"""
        medications = Medication.query.filter_by(pet_id=self.pet.id).all()
        
        if not medications:
            return
        
        for med in medications:
            if med.end_date and med.end_date < datetime.now().date():
                continue  # Skip completed medications
            
            # Check if medication course is overdue
            if med.end_date and med.end_date < datetime.now().date() + timedelta(days=7):
                self._add_insight(
                    insight_type='recommendation',
                    severity='info',
                    title=f'Medication Course Ending Soon',
                    description=f'Medication "{med.name}" is scheduled to end soon. Ensure you have follow-up treatment if needed.',
                    recommendation='Schedule a vet appointment if continued medication is required.',
                    analysis_data={'medication': med.name, 'end_date': str(med.end_date)}
                )
    
    def _analyze_activity_levels(self):
        """Analyze activity patterns"""
        seven_days_ago = datetime.now() - timedelta(days=7)
        activities = PetActivity.query.filter_by(
            pet_id=self.pet.id
        ).filter(PetActivity.activity_date >= seven_days_ago.date()).all()
        
        if len(activities) == 0:
            self._add_insight(
                insight_type='recommendation',
                severity='info',
                title='No Activity Recorded',
                description='No activity has been logged in the last 7 days.',
                recommendation='Ensure your pet gets regular exercise. Start logging activities to monitor health.',
                analysis_data={'days_since_activity': 7}
            )
        elif len(activities) < 3:
            self._add_insight(
                insight_type='trend',
                severity='info',
                title='Low Activity Level',
                description=f'Only {len(activities)} activities logged in the last 7 days.',
                recommendation='Increase physical activity for better health. Regular exercise helps maintain weight and mental health.',
                analysis_data={'activity_count': len(activities)}
            )
    
    def _analyze_health_patterns(self):
        """Analyze overall health record patterns"""
        health_records = HealthRecord.query.filter_by(
            pet_id=self.pet.id
        ).order_by(HealthRecord.date.desc()).limit(10).all()
        
        if len(health_records) < 3:
            self._add_insight(
                insight_type='recommendation',
                severity='info',
                title='Build Health Record History',
                description='Limited health record history available for analysis.',
                recommendation='Log regular health records (temperature, weight, notes) for better AI insights.',
                analysis_data={'record_count': len(health_records)}
            )
            return
        
        # Check for concerning notes
        concerning_keywords = ['pain', 'vomit', 'diarrhea', 'lethargy', 'cough', 'seizure', 'limping']
        concerning_records = []
        
        for record in health_records:
            if record.notes:
                notes_lower = record.notes.lower()
                if any(keyword in notes_lower for keyword in concerning_keywords):
                    concerning_records.append(record)
        
        if concerning_records:
            self._add_insight(
                insight_type='alert',
                severity='warning',
                title='Health Concerns in Recent Records',
                description=f'Concerning symptoms found in {len(concerning_records)} recent health record(s).',
                recommendation='Review health records and consult a veterinarian if symptoms persist.',
                analysis_data={'concerning_count': len(concerning_records)}
            )
    
    def _generate_health_recommendations(self):
        """Generate personalized health recommendations"""
        age = self.pet.age
        species = self.pet.species.lower()
        
        # Age-based recommendations
        if age and age > 7:
            self._add_insight(
                insight_type='recommendation',
                severity='info',
                title='Senior Pet Care',
                description=f'Your {species} is {age} years old and may benefit from senior pet care.',
                recommendation='Consider more frequent vet checkups, joint supplements, and modified exercise routines.',
                analysis_data={'age': age}
            )
        
        # Species-specific recommendations
        if species == 'dog':
            self._add_insight(
                insight_type='recommendation',
                severity='info',
                title='Dog Health Tips',
                description='Maintain regular vaccination schedules and dental care.',
                recommendation='Schedule annual vaccinations and dental checkups to prevent common dog health issues.',
                analysis_data={'species': species}
            )
        elif species == 'cat':
            self._add_insight(
                insight_type='recommendation',
                severity='info',
                title='Cat Health Tips',
                description='Monitor for common feline health issues like kidney disease.',
                recommendation='Ensure adequate hydration, monitor litter box habits, and schedule regular checkups.',
                analysis_data={'species': species}
            )
    
    def _add_insight(self, insight_type, severity, title, description, recommendation=None, analysis_data=None):
        """Helper to add an insight"""
        self.insights.append({
            'type': insight_type,
            'severity': severity,
            'title': title,
            'description': description,
            'recommendation': recommendation,
            'data': analysis_data or {}
        })
    
    def save_insights(self):
        """Save generated insights to database"""
        # Clear old insights
        HealthInsight.query.filter_by(pet_id=self.pet.id).delete()
        
        # Save new insights
        for insight in self.insights:
            health_insight = HealthInsight(
                pet_id=self.pet.id,
                insight_type=insight['type'],
                severity=insight['severity'],
                title=insight['title'],
                description=insight['description'],
                recommendation=insight['recommendation'],
                analysis_data=insight['data']
            )
            db.session.add(health_insight)
        
        db.session.commit()


def analyze_pet_health(pet_id):
    """Analyze pet health and save insights"""
    analyzer = HealthAnalyzer(pet_id)
    analyzer.analyze_all()
    analyzer.save_insights()
    return analyzer.insights
