"""Clinic finder: real vet clinics from OpenStreetMap (see app/services/vet_finder.py)."""
from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user

from app.models.pet import Pet
from app.services import vet_finder as vf

services_bp = Blueprint('services', __name__, url_prefix='/services')


@services_bp.route('/find-clinics')
@login_required
def find_clinics():
    pets = Pet.query.filter_by(owner_id=current_user.id).order_by(Pet.id).all()
    return render_template('services/find_clinics.html',
                           your_clinics=vf.known_clinics(current_user.id),
                           pets=[{'id': p.id, 'name': p.name} for p in pets],
                           center=vf.default_center(),
                           emergency=request.args.get('emergency') == '1',
                           country=vf.COUNTRY)


@services_bp.route('/api/vets')
@login_required
def vets_near():
    """Vet clinics near a point. The point is rounded to about 100 m and not stored."""
    point = vf.parse_point(request.args.get('lat'), request.args.get('lng'))
    if not point:
        return jsonify({'ok': False, 'error': 'bad_point'}), 400
    try:
        radius = int(request.args.get('radius', vf.DEFAULT_RADIUS_M))
    except ValueError:
        radius = vf.DEFAULT_RADIUS_M
    radius = max(500, min(radius, vf.MAX_RADIUS_M))
    key = (point[0], point[1], radius)
    if vf.clinic_cache.get(key) is None and vf.fallback_cache.get(key) is None and not vf.allow_search(current_user.id):
        return jsonify({'ok': False, 'error': 'too_many'}), 429
    try:
        result, cached = vf.clinics_near(point[0], point[1], radius)
    except vf.FinderError:
        return jsonify({'ok': False, 'error': 'unavailable'}), 502
    return jsonify({'ok': True, 'center': {'lat': point[0], 'lng': point[1]}, 'radius': radius,
                    'clinics': result['clinics'], 'partial': result['partial'], 'cached': cached})


@services_bp.route('/api/geocode')
@login_required
def geocode():
    """Area, street or postcode -> a point to search around."""
    q = (request.args.get('q') or '').strip()
    if not q or len(q) > 120:
        return jsonify({'ok': False, 'error': 'bad_query'}), 400
    lang = 'zh' if request.args.get('lang') == 'zh' else 'en'
    if vf.place_cache.get((' '.join(q.split()).lower(), vf.COUNTRY, lang)) is None and not vf.allow_search(current_user.id):
        return jsonify({'ok': False, 'error': 'too_many'}), 429
    try:
        place, _ = vf.geocode(q, lang)
    except vf.FinderError:
        return jsonify({'ok': False, 'error': 'unavailable'}), 502
    if not place:
        return jsonify({'ok': False, 'error': 'not_found'}), 404
    return jsonify({'ok': True, **place})
