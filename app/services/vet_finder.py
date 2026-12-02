"""Find real vet clinics near a point, from OpenStreetMap (free, no API key).

- Clinics come from the Overpass API: everything tagged amenity=veterinary within a radius.
  The public Overpass servers are often at capacity, so PawPal tries each in OVERPASS_URLS (skipping
  one that failed in the last few minutes), then falls back to Nominatim's amenity search. That list is shorter (Nominatim caps it), so the result is
  marked `partial` and cached for only a few minutes, letting a later search get the full list.
- A typed area or postcode is turned into a point with Nominatim (OpenStreetMap's geocoder).
- Privacy: the browser's location is rounded to about 100 m here before it goes anywhere, and is
  not stored. OpenStreetMap's servers see PawPal's server, not the user's phone.
- Fair use: results are cached (clinics for a day, places for a week), Nominatim calls are spaced
  at least a second apart as its policy asks, each user gets a small number of searches per
  minute, and requests identify PawPal with a generic User-Agent.
- Data is community-maintained: phone numbers or hours may be missing, so results link to the
  OpenStreetMap entry where anyone can fix them.
"""
import math
import os
import threading
import time
from collections import defaultdict, deque

import requests

# Public Overpass servers, tried in order. The main one is often at capacity; the second is a public
# mirror run by VK (maps.mail.ru) and listed on the OpenStreetMap wiki. Set OVERPASS_URLS to change.
OVERPASS_URLS = [u.strip() for u in os.environ.get(
    'OVERPASS_URLS', 'https://overpass-api.de/api/interpreter,https://maps.mail.ru/osm/tools/overpass/api/interpreter'
).split(',') if u.strip()]
SERVER_COOLDOWN = 5 * 60      # skip a server for this long after it fails
NOMINATIM_URL = os.environ.get('NOMINATIM_URL', 'https://nominatim.openstreetmap.org/search')
USER_AGENT = 'PawPal/1.0 (pet care app; clinic finder)'
COUNTRY = os.environ.get('CLINIC_SEARCH_COUNTRY', 'sg').strip().lower()   # '' = anywhere
DEFAULT_CENTER = os.environ.get('PAWPAL_MAP_CENTER', '1.3521,103.8198')    # Singapore

DEFAULT_RADIUS_M = 5000
MAX_RADIUS_M = 20000
MAX_RESULTS = 40
CLINIC_TTL = 24 * 3600
PLACE_TTL = 7 * 24 * 3600
SEARCHES_PER_MINUTE = 10
TIMEOUT = 20
OVERPASS_TIMEOUT = 8
_server_down_until = {}
FALLBACK_TTL = 15 * 60


class FinderError(Exception):
    """OpenStreetMap could not be reached or answered with an error."""


class _TTLCache:
    def __init__(self, ttl, size=500):
        self.ttl, self.size, self.data, self.lock = ttl, size, {}, threading.Lock()

    def get(self, key):
        with self.lock:
            hit = self.data.get(key)
            if hit and hit[0] > time.time():
                return hit[1]
            self.data.pop(key, None)
            return None

    def put(self, key, value):
        with self.lock:
            if len(self.data) >= self.size:
                self.data.pop(min(self.data, key=lambda k: self.data[k][0]))
            self.data[key] = (time.time() + self.ttl, value)

    def clear(self):
        with self.lock:
            self.data.clear()


clinic_cache = _TTLCache(CLINIC_TTL)
place_cache = _TTLCache(PLACE_TTL)
fallback_cache = _TTLCache(FALLBACK_TTL)
_nominatim_lock = threading.Lock()
_last_nominatim = [0.0]
_user_searches = defaultdict(deque)


def allow_search(user_id, now=None):
    """At most SEARCHES_PER_MINUTE uncached lookups per user per minute (per server process)."""
    now = now or time.time()
    q = _user_searches[user_id]
    while q and q[0] < now - 60:
        q.popleft()
    if len(q) >= SEARCHES_PER_MINUTE:
        return False
    q.append(now)
    return True


def default_center():
    try:
        lat, lng = (float(x) for x in DEFAULT_CENTER.split(','))
        return {'lat': lat, 'lng': lng}
    except ValueError:
        return {'lat': 1.3521, 'lng': 103.8198}


def parse_point(lat, lng):
    """Validated point rounded to 3 decimals (about 100 m), or None."""
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    return round(lat, 3), round(lng, 3)


def distance_km(lat1, lng1, lat2, lng2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _http(method, url, timeout=TIMEOUT, **kw):
    headers = {'User-Agent': USER_AGENT, 'Accept': 'application/json'}
    try:
        resp = requests.request(method, url, headers=headers, timeout=timeout, **kw)
    except requests.RequestException as e:
        raise FinderError(str(e)) from e
    if resp.status_code != 200:
        raise FinderError(f'HTTP {resp.status_code}')
    try:
        return resp.json()
    except ValueError as e:
        raise FinderError('not JSON') from e


def _address(t):
    street = ' '.join(x for x in (t.get('addr:housenumber'), t.get('addr:street')) if x)
    unit = t.get('addr:unit')
    parts = [street + (f' #{unit}' if unit and not unit.startswith('#') else (f' {unit}' if unit else ''))]
    parts += [t.get('addr:place') or '', t.get('addr:postcode') or '']
    return ', '.join(p.strip() for p in parts if p and p.strip())


def _dedupe(clinics):
    """OpenStreetMap sometimes maps one clinic twice (a point and a building). Keep the first
    (nearest) of entries with the same name within 200 m, merging in any details it lacks."""
    out = []
    for c in clinics:
        twin = next((o for o in out if c['name'] and o['name'].lower() == c['name'].lower()
                     and distance_km(o['lat'], o['lng'], c['lat'], c['lng']) < 0.2), None)
        if twin is None:
            out.append(c)
            continue
        for k in ('phone', 'website', 'hours', 'address'):
            twin[k] = twin[k] or c[k]
        twin['emergency'] = twin['emergency'] or c['emergency']
    return out


def parse_overpass(data, lat, lng):
    """Overpass JSON -> sorted list of clinic dicts."""
    out = []
    for el in data.get('elements', []):
        t = el.get('tags') or {}
        if el.get('type') == 'node':
            clat, clng = el.get('lat'), el.get('lon')
        else:
            c = el.get('center') or {}
            clat, clng = c.get('lat'), c.get('lon')
        if clat is None or clng is None:
            continue
        hours = (t.get('opening_hours') or '').strip()
        out.append({
            'id': f"{el.get('type')}/{el.get('id')}",
            'name': t.get('name:en') or t.get('name') or '',
            'lat': clat, 'lng': clng,
            'distance_km': round(distance_km(lat, lng, clat, clng), 2),
            'phone': t.get('phone') or t.get('contact:phone') or '',
            'website': t.get('website') or t.get('contact:website') or '',
            'hours': hours,
            'address': _address(t),
            'emergency': hours.replace(' ', '') in ('24/7', 'Mo-Su00:00-24:00') or t.get('emergency') == 'yes',
            'osm_url': f"https://www.openstreetmap.org/{el.get('type')}/{el.get('id')}",
        })
    out.sort(key=lambda c: (c['distance_km'], c['name'] == ''))
    return _dedupe(out)[:MAX_RESULTS]


def parse_nominatim(data, lat, lng, radius_m):
    """Nominatim amenity search -> clinic dicts within the radius (same shape as parse_overpass)."""
    out = []
    for x in data or []:
        try:
            clat, clng = float(x['lat']), float(x['lon'])
        except (KeyError, TypeError, ValueError):
            continue
        d = distance_km(lat, lng, clat, clng)
        if d * 1000 > radius_m:
            continue
        t = dict(x.get('extratags') or {})
        a = x.get('address') or {}
        t.setdefault('addr:housenumber', a.get('house_number'))
        t.setdefault('addr:street', a.get('road'))
        t.setdefault('addr:postcode', a.get('postcode'))
        hours = (t.get('opening_hours') or '').strip()
        out.append({
            'id': f"{x.get('osm_type')}/{x.get('osm_id')}",
            'name': x.get('name') or '',
            'lat': clat, 'lng': clng, 'distance_km': round(d, 2),
            'phone': t.get('phone') or t.get('contact:phone') or '',
            'website': t.get('website') or t.get('contact:website') or '',
            'hours': hours,
            'address': _address({k: v for k, v in t.items() if v}),
            'emergency': hours.replace(' ', '') in ('24/7', 'Mo-Su00:00-24:00') or t.get('emergency') == 'yes',
            'osm_url': f"https://www.openstreetmap.org/{x.get('osm_type')}/{x.get('osm_id')}",
        })
    out.sort(key=lambda c: (c['distance_km'], c['name'] == ''))
    return _dedupe(out)[:MAX_RESULTS]


def _nominatim(params):
    """One Nominatim request, spaced at least a second after the previous one."""
    with _nominatim_lock:
        wait = 1.0 - (time.time() - _last_nominatim[0])
        if wait > 0:
            time.sleep(wait)
        try:
            return _http('GET', NOMINATIM_URL, params=params)
        finally:
            _last_nominatim[0] = time.time()


def clinics_near(lat, lng, radius_m=DEFAULT_RADIUS_M):
    """(result, from_cache), result = {'clinics': [...], 'partial': bool}.
    lat/lng must already be rounded by parse_point."""
    radius_m = max(500, min(int(radius_m), MAX_RADIUS_M))
    key = (lat, lng, radius_m)
    hit = clinic_cache.get(key) or fallback_cache.get(key)
    if hit is not None:
        return hit, True
    query = (f'[out:json][timeout:{OVERPASS_TIMEOUT}];'
             f'nwr["amenity"="veterinary"](around:{radius_m},{lat},{lng});'
             f'out center tags {MAX_RESULTS * 2};')
    now = time.time()
    servers = [u for u in OVERPASS_URLS if _server_down_until.get(u, 0) <= now] or OVERPASS_URLS[:1]
    for url in servers:
        try:
            data = _http('GET', url, timeout=OVERPASS_TIMEOUT + 2, params={'data': query})
        except FinderError:
            _server_down_until[url] = time.time() + SERVER_COOLDOWN
            continue
        _server_down_until.pop(url, None)
        result = {'clinics': parse_overpass(data, lat, lng), 'partial': False}
        clinic_cache.put(key, result)
        return result, False
    # Fallback: Nominatim's amenity search inside the bounding box of the circle
    dlat = radius_m / 111320
    dlng = radius_m / (111320 * max(math.cos(math.radians(lat)), 0.01))
    params = {'amenity': 'veterinary', 'format': 'jsonv2', 'limit': 40, 'extratags': 1, 'addressdetails': 1,
              'bounded': 1, 'viewbox': f'{lng - dlng},{lat + dlat},{lng + dlng},{lat - dlat}'}
    data = _nominatim(params)
    result = {'clinics': parse_nominatim(data, lat, lng, radius_m), 'partial': True}
    fallback_cache.put(key, result)
    return result, False


def geocode(q, lang='en'):
    """Place name / postcode -> {'lat','lng','label'} or None. (result, from_cache)"""
    q = ' '.join((q or '').split())[:120]
    if not q:
        return None, True
    key = (q.lower(), COUNTRY, lang)
    hit = place_cache.get(key)
    if hit is not None:
        return (hit or None), True
    params = {'q': q, 'format': 'jsonv2', 'limit': 1, 'accept-language': lang}
    if COUNTRY:
        params['countrycodes'] = COUNTRY
    data = _nominatim(params)       # Nominatim's policy: at most one request per second
    if not data:
        place_cache.put(key, {})
        return None, False
    top = data[0]
    try:
        result = {'lat': round(float(top['lat']), 5), 'lng': round(float(top['lon']), 5),
                  'label': top.get('display_name', q)}
    except (KeyError, TypeError, ValueError):
        return None, False
    place_cache.put(key, result)
    return result, False


def known_clinics(user_id):
    """Clinics this user already uses: vets in their pets' passports and past appointments."""
    from app.models.pet import Pet
    from app.models.appointment import Appointment
    seen, out = set(), []

    def add(name, phone='', address='', vet='', source=''):
        name = (name or '').strip()
        if not name or name.lower() in seen:
            return
        seen.add(name.lower())
        out.append({'name': name, 'phone': (phone or '').strip(), 'address': (address or '').strip(),
                    'vet': (vet or '').strip(), 'source': source})

    pets = Pet.query.filter_by(owner_id=user_id).order_by(Pet.id).all()
    for p in pets:
        add(getattr(p, 'vet_clinic', None), getattr(p, 'vet_phone', None), '', getattr(p, 'vet_name', None), p.name)
    if pets:
        appts = Appointment.query.filter(Appointment.pet_id.in_([p.id for p in pets])) \
            .order_by(Appointment.date.desc()).limit(30).all()
        for a in appts:
            add(a.clinic_name, a.clinic_phone, a.clinic_address, a.veterinarian, '')
    return out
