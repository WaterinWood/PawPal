from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required
import os

services_bp = Blueprint('services', __name__, url_prefix='/services')

# Pre-populated clinic data (in real app, this could come from a database or API)
# This includes sample pet clinics that can be searched
SAMPLE_CLINICS = [
    {
        'id': 1,
        'name': 'Downtown Pet Clinic',
        'address': '123 Main Street',
        'phone': '(555) 123-4567',
        'email': 'info@downtownpetclinic.com',
        'website': 'www.downtownpetclinic.com',
        'hours': 'Mon-Fri: 8AM-6PM, Sat: 9AM-2PM',
        'services': ['Vaccinations', 'Surgery', 'Dental', 'Emergency'],
        'rating': 4.8,
        'reviews': 156,
        'lat': 40.7128,
        'lng': -74.0060,
        'distance_km': 0.5,
        'website_url': '#'
    },
    {
        'id': 2,
        'name': 'Westside Animal Hospital',
        'address': '456 Oak Avenue',
        'phone': '(555) 234-5678',
        'email': 'contact@westsideah.com',
        'website': 'www.westsideah.com',
        'hours': 'Mon-Sun: 8AM-8PM',
        'services': ['Vaccinations', 'Grooming', 'Boarding', 'Dental'],
        'rating': 4.6,
        'reviews': 203,
        'lat': 40.7200,
        'lng': -74.0150,
        'distance_km': 1.2,
        'website_url': '#'
    },
    {
        'id': 3,
        'name': 'Eastside Emergency Vet',
        'address': '789 Elm Street',
        'phone': '(555) 345-6789',
        'email': 'emergency@eastside-vet.com',
        'website': 'www.eastside-vet.com',
        'hours': '24/7 Emergency Service',
        'services': ['Emergency', 'Surgery', 'ICU', 'Trauma'],
        'rating': 4.9,
        'reviews': 89,
        'lat': 40.7250,
        'lng': -73.9950,
        'distance_km': 0.8,
        'website_url': '#'
    },
    {
        'id': 4,
        'name': 'North Park Veterinary Center',
        'address': '321 Park Road',
        'phone': '(555) 456-7890',
        'email': 'info@northparkvet.com',
        'website': 'www.northparkvet.com',
        'hours': 'Mon-Fri: 9AM-5PM, Sat: 10AM-3PM',
        'services': ['Vaccinations', 'Preventive Care', 'Nutrition', 'Behavior'],
        'rating': 4.7,
        'reviews': 142,
        'lat': 40.7300,
        'lng': -74.0000,
        'distance_km': 2.1,
        'website_url': '#'
    },
    {
        'id': 5,
        'name': 'South Animal Care Clinic',
        'address': '654 Beach Boulevard',
        'phone': '(555) 567-8901',
        'email': 'care@southanimal.com',
        'website': 'www.southanimal.com',
        'hours': 'Mon-Fri: 8AM-6PM, Sat-Sun: 10AM-4PM',
        'services': ['Vaccinations', 'Surgery', 'Ultrasound', 'Lab Work'],
        'rating': 4.5,
        'reviews': 176,
        'lat': 40.7050,
        'lng': -74.0100,
        'distance_km': 1.5,
        'website_url': '#'
    }
]


@services_bp.route('/find-clinics', methods=['GET', 'POST'])
@login_required
def find_clinics():
    """Find nearby pet clinics"""
    clinics = SAMPLE_CLINICS
    search_query = request.args.get('q', '').lower()
    service_filter = request.args.get('service', '')
    
    # Filter by search query (clinic name or address)
    if search_query:
        clinics = [c for c in clinics if search_query in c['name'].lower() or search_query in c['address'].lower()]
    
    # Filter by service
    if service_filter:
        clinics = [c for c in clinics if service_filter in c['services']]
    
    # Sort by distance
    clinics = sorted(clinics, key=lambda x: x['distance_km'])
    
    # Get unique services for filter dropdown
    all_services = set()
    for clinic in SAMPLE_CLINICS:
        all_services.update(clinic['services'])
    all_services = sorted(list(all_services))
    
    return render_template('services/find_clinics.html', 
                         clinics=clinics, 
                         search_query=request.args.get('q', ''),
                         service_filter=service_filter,
                         all_services=all_services)


@services_bp.route('/api/clinics', methods=['GET'])
@login_required
def get_clinics_api():
    """API endpoint to get clinics data for map"""
    clinics = SAMPLE_CLINICS
    
    # Filter by service if specified
    service_filter = request.args.get('service', '')
    if service_filter:
        clinics = [c for c in clinics if service_filter in c['services']]
    
    # Prepare data for map
    clinics_data = [{
        'id': c['id'],
        'name': c['name'],
        'lat': c['lat'],
        'lng': c['lng'],
        'address': c['address'],
        'phone': c['phone'],
        'rating': c['rating'],
        'distance_km': c['distance_km']
    } for c in clinics]
    
    return jsonify(clinics_data)


@services_bp.route('/clinic/<int:clinic_id>', methods=['GET'])
@login_required
def clinic_details(clinic_id):
    """Get detailed information about a specific clinic"""
    clinic = next((c for c in SAMPLE_CLINICS if c['id'] == clinic_id), None)
    
    if not clinic:
        return jsonify({'error': 'Clinic not found'}), 404
    
    return jsonify(clinic)


@services_bp.route('/nearby-clinics', methods=['GET'])
@login_required
def nearby_clinics():
    """Show nearby clinics based on user's current location"""
    clinics = sorted(SAMPLE_CLINICS, key=lambda x: x['distance_km'])[:3]  # Return 3 closest
    return render_template('services/nearby_clinics.html', clinics=clinics)
