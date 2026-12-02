"""The care engine: turns a pet's records into a daily routine, a wellness score,
human-age estimates and a short list of "next best actions".

Everything here is plain rule-based Python so it works offline and is easy to test.
"""
from datetime import date, datetime, timedelta
import math


def _t(text, **kw):
    """Translate when a request/locale is active; plain %-formatting otherwise (CLI, tests)."""
    try:
        from flask_babel import gettext
        return gettext(text, **kw)
    except Exception:
        return text % kw if kw else text

from app.models.care import CareLog, WeightLog
from app.models.medication import Medication, FeedingSchedule
from app.models.reminder import Reminder
from app.models.appointment import Appointment
from app.models.vaccination import Vaccination
from app.models.allergy import Allergy
from app.models.activity import PetActivity
from app.models.health import HealthRecord
from app.timeutil import local_today, local_now  # noqa: F401


# ---------------------------------------------------------------------------
# Daily routine
# ---------------------------------------------------------------------------

SLOTS = [
    ('morning', 'Morning', '🌅'),
    ('midday', 'Midday', '☀️'),
    ('evening', 'Evening', '🌙'),
    ('anytime', 'Any time today', '🕐'),
]

MEAL_NAMES = {1: 'Breakfast', 2: 'Dinner', 3: 'Supper'}


def _slot_for(time_str):
    """Map 'HH:MM' to a slot key."""
    if not time_str:
        return 'anytime'
    try:
        hour = int(str(time_str).split(':')[0])
    except ValueError:
        return 'anytime'
    if hour < 11:
        return 'morning'
    if hour < 16:
        return 'midday'
    return 'evening'


import calendar
import functools
import re as _re

_COUNT_WORDS = [(('four times', 'qid', '4 times', '4x'), 4), (('three times', 'thrice', 'tid', '3 times', '3x'), 3),
                (('twice', 'bid', '2 times', '2x'), 2), (('once', 'daily', 'every day', 'sid', 'a day', 'per day'), 1)]


@functools.lru_cache(maxsize=512)
def parse_schedule(frequency):
    """Turn a free-text frequency into a schedule.

    Returns dict(kind, per_dose_day, every, weekdays, recognized):
      kind: daily | every_n_days | weekdays | every_n_weeks | every_n_months | prn
    """
    f = (frequency or '').lower().strip()
    out = {'kind': 'daily', 'per_dose_day': 1, 'every': 1, 'weekdays': None, 'recognized': True}
    if not f:
        return out
    if any(w in f for w in ('as needed', 'prn', 'when needed', 'if needed')):
        return dict(out, kind='prn', per_dose_day=0)
    m = _re.search(r'every\s+(\d+)\s*(hours?|hrs?|h)\b', f)
    if m:
        n = max(1, int(m.group(1)))
        if n <= 24:
            return dict(out, per_dose_day=max(1, min(6, round(24 / n))))
        return dict(out, kind='every_n_days', every=max(1, round(n / 24)))
    if any(w in f for w in ('every other day', 'alternate day', 'every second day', 'eod')):
        return dict(out, kind='every_n_days', every=2)
    m = _re.search(r'every\s+(\d+)\s*days?', f)
    if m:
        n = max(1, int(m.group(1)))
        return dict(out, kind='every_n_days' if n > 1 else 'daily', every=n)
    if _re.search(r'(twice|2x|2 times)\s*(a|per)?\s*week', f):
        return dict(out, kind='weekdays', weekdays=(0, 3))
    if _re.search(r'(three times|3x|3 times)\s*(a|per)?\s*week', f):
        return dict(out, kind='weekdays', weekdays=(0, 2, 4))
    m = _re.search(r'every\s+(\d+)\s*weeks?', f)
    if m or 'fortnight' in f:
        return dict(out, kind='every_n_weeks', every=max(1, int(m.group(1))) if m else 2)
    if 'week' in f:
        return dict(out, kind='every_n_weeks', every=1)
    m = _re.search(r'every\s+(\d+)\s*months?', f)
    if m or 'quarterly' in f:
        return dict(out, kind='every_n_months', every=max(1, int(m.group(1))) if m else 3)
    if 'month' in f:
        return dict(out, kind='every_n_months', every=1)
    for words, n in _COUNT_WORDS:
        if any(w in f for w in words):
            return dict(out, per_dose_day=n)
    return dict(out, recognized=False)


def doses_per_day(frequency):
    """Backwards-compatible summary: (doses on a due day, cadence)."""
    sch = parse_schedule(frequency)
    cadence = {'daily': 'daily', 'prn': 'prn', 'every_n_days': 'alternate' if sch['every'] == 2 else 'every_n_days',
               'weekdays': 'weekly', 'every_n_weeks': 'weekly', 'every_n_months': 'monthly'}[sch['kind']]
    return sch['per_dose_day'], cadence


def _med_due_on(med, day):
    if med.start_date and day < med.start_date:
        return 0
    if med.end_date and day > med.end_date:
        return 0
    if med.is_active is False:
        return 0
    sch = parse_schedule(med.frequency)
    start = med.start_date or day
    n = sch['per_dose_day']
    kind = sch['kind']
    if kind == 'every_n_days':
        return n if (day - start).days % sch['every'] == 0 else 0
    if kind == 'weekdays':
        offset = (day - start).days % 7
        return n if offset in sch['weekdays'] else 0
    if kind == 'every_n_weeks':
        return n if (day - start).days % (7 * sch['every']) == 0 else 0
    if kind == 'every_n_months':
        months = (day.year - start.year) * 12 + day.month - start.month
        if months % sch['every']:
            return 0
        due_day = min(start.day, calendar.monthrange(day.year, day.month)[1])   # 31st → 30th/28th…
        return n if day.day == due_day else 0
    return n


DOSE_SLOTS = {1: ['morning'], 2: ['morning', 'evening'], 3: ['morning', 'midday', 'evening'],
              4: ['morning', 'midday', 'evening', 'evening']}

# Species-aware basics so every pet gets a sensible routine even with no data entered.
SPECIES_BASICS = {
    'Dog': [
        ('walk-am', 'Morning walk', '🦮', 'morning', '20-30 min sniff walk'),
        ('walk-pm', 'Evening walk', '🦮', 'evening', 'Burn off the day\'s energy'),
        ('water', 'Fresh water', '💧', 'anytime', 'Wash and refill the bowl'),
        ('brain', '10 min training or puzzle', '🧩', 'anytime', 'Mental exercise tires dogs out as much as walks'),
    ],
    'Cat': [
        ('play', 'Play session', '🪶', 'evening', '10-15 min wand toy — let them "catch" it at the end'),
        ('litter', 'Scoop litter box', '🧹', 'anytime', 'Note any change in amount or colour'),
        ('water', 'Fresh water', '💧', 'anytime', 'Cats drink more from wide bowls or fountains'),
    ],
    'Rabbit': [
        ('hay', 'Refill hay', '🌾', 'morning', 'Unlimited hay should be ~80% of the diet'),
        ('greens', 'Fresh greens', '🥬', 'evening', 'About a packed cup per 2 kg body weight'),
        ('droppings', 'Check droppings', '🔍', 'anytime', 'Fewer or smaller droppings can mean GI stasis — call a vet'),
        ('water', 'Fresh water', '💧', 'anytime', ''),
    ],
}
DEFAULT_BASICS = [
    ('water', 'Fresh water', '💧', 'anytime', ''),
    ('check', 'Health check — eyes, coat, appetite', '👀', 'anytime', ''),
]


def load_plan(pet):
    """Fetch the pet's feeding plans and medications once (reused for every day of a streak)."""
    return (FeedingSchedule.query.filter_by(pet_id=pet.id).all(), Medication.query.filter_by(pet_id=pet.id).all())


def _existed_on(obj, day):
    """Did this pet/plan item exist on local `day`? created_at is stored in UTC."""
    from app.timeutil import utc_to_local_date
    created = getattr(obj, 'created_at', None)
    return not created or utc_to_local_date(created) <= day


def routine_for(pet, day=None, plan=None):
    """Return the list of routine task dicts for a pet on a given day.

    Items added after `day` are left out, so adding a meal plan or medicine today
    doesn't retroactively fail past days (and break the streak).
    Each task: key, title, detail, icon, slot, kind.
    Reminder tasks are added separately (see tasks_for_today) because they are one-offs.
    """
    day = day or local_today()
    tasks = []
    feedings, meds = plan if plan is not None else load_plan(pet)

    for fs in feedings:
        if not _existed_on(fs, day):
            continue
        times = [t for t in (fs.time_1, fs.time_2, fs.time_3) if t]
        if not times:
            times = [None]
        for n, t in enumerate(times, start=1):
            meal = _t(MEAL_NAMES.get(n, 'Meal') if len(times) > 1 else 'Meal')
            tasks.append({
                'key': f'feed-{fs.id}-{n}',
                'title': _t('%(meal)s: %(amount)s %(food)s', meal=meal, amount=fs.amount, food=fs.food_name),
                'detail': (_t('at %(time)s', time=t) if t else '') + (f' · {fs.dietary_restrictions}' if fs.dietary_restrictions else ''),
                'icon': '🍽️', 'slot': _slot_for(t), 'kind': 'feeding', 'time': t,
            })

    for med in meds:
        if not _existed_on(med, day):
            continue
        n_doses = _med_due_on(med, day)
        slots = DOSE_SLOTS.get(n_doses, ['anytime'] * n_doses)
        recognized = parse_schedule(med.frequency)['recognized']
        for n in range(1, n_doses + 1):
            label = _t(' (dose %(n)s of %(total)s)', n=n, total=n_doses) if n_doses > 1 else ''
            detail = med.reason or med.frequency
            if not recognized:
                detail = _t('Schedule "%(freq)s" not recognised — check the dose plan with your vet',
                            freq=med.frequency)
            tasks.append({
                'key': f'med-{med.id}-{n}',
                'title': _t('Give %(name)s %(dose)s', name=med.name, dose=med.dosage) + label,
                'detail': detail,
                'icon': '💊', 'slot': slots[n - 1], 'kind': 'medication', 'time': None,
            })

    have_water = False
    for key, title, icon, slot, detail in SPECIES_BASICS.get(pet.species, DEFAULT_BASICS):
        if key == 'water':
            have_water = True
        tasks.append({'key': f'basic-{key}', 'title': title, 'detail': detail, 'icon': icon,
                      'slot': slot, 'kind': 'basic', 'time': None})
    if not have_water:
        tasks.append({'key': 'basic-water', 'title': 'Fresh water', 'detail': '', 'icon': '💧',
                      'slot': 'anytime', 'kind': 'basic', 'time': None})

    order = {s[0]: i for i, s in enumerate(SLOTS)}
    tasks.sort(key=lambda t: (order[t['slot']], t.get('time') or '99:99'))
    return tasks


def done_map(pet_ids, day):
    """{(pet_id, task_key): CareLog} for a day."""
    if not pet_ids:
        return {}
    logs = CareLog.query.filter(CareLog.pet_id.in_(pet_ids), CareLog.log_date == day).all()
    return {(l.pet_id, l.task_key): l for l in logs}


def tasks_for_today(pet, user_id, done=None, day=None, include_reminders=True):
    """Routine + today's/overdue reminders, with done-state, grouped by slot.
    The sitter page passes include_reminders=False: reminders are the owner's own errands."""
    day = day or local_today()
    done = done if done is not None else done_map([pet.id], day)
    tasks = routine_for(pet, day)

    reminders = []
    if include_reminders:
        reminders = Reminder.query.filter(
            Reminder.pet_id == pet.id, Reminder.user_id == user_id,
            Reminder.is_completed == False,  # noqa: E712
            Reminder.reminder_date <= day,
        ).order_by(Reminder.reminder_date).all()
        # keep reminders ticked off today on the list (so they can be unticked and totals stay stable)
        done_ids = [int(k.split('-', 1)[1]) for (pid, k) in done if pid == pet.id and k.startswith('rem-')
                    and k.split('-', 1)[1].isdigit()]
        if done_ids:
            reminders += Reminder.query.filter(Reminder.id.in_(done_ids), Reminder.pet_id == pet.id,
                                               Reminder.is_completed == True).all()  # noqa: E712
    for r in reminders:
        overdue = r.reminder_date < day
        tasks.append({
            'key': f'rem-{r.id}', 'title': r.title,
            'detail': _t('Overdue since %(date)s', date=r.reminder_date.strftime('%d %b')) if overdue else (r.description or ''),
            'icon': r.get_emoji, 'slot': 'anytime', 'kind': 'reminder', 'time': None, 'overdue': overdue,
        })

    for t in tasks:
        log = done.get((pet.id, t['key']))
        t['done'] = bool(log)
        t['done_by'] = log.done_by if log else None
        t['done_at'] = log.done_at if log else None

    groups = []
    for key, label, icon in SLOTS:
        items = [t for t in tasks if t['slot'] == key]
        if items:
            groups.append({'key': key, 'label': label, 'icon': icon, 'tasks': items})
    total = len(tasks)
    completed = sum(1 for t in tasks if t['done'])
    return {'groups': groups, 'total': total, 'done': completed,
            'pct': int(round(100 * completed / total)) if total else 100}


def completion_ratio(pet, day, done=None, plan=None):
    """Share of the pet's routine done on `day`; None if the pet didn't exist yet."""
    if not _existed_on(pet, day):
        return None
    tasks = routine_for(pet, day, plan)
    if not tasks:
        return 1.0
    done = done if done is not None else done_map([pet.id], day)
    return sum(1 for t in tasks if (pet.id, t['key']) in done) / len(tasks)


def _logs_by_day(pet_ids, since):
    by_day = {}
    for l in CareLog.query.filter(CareLog.pet_id.in_(pet_ids), CareLog.log_date >= since).all():
        by_day.setdefault(l.log_date, {})[(l.pet_id, l.task_key)] = l
    return by_day


def streak(pets, today=None, threshold=0.8, max_days=365):
    """Consecutive days (ending today, or yesterday if today is not finished yet)
    where every pet's routine was at least `threshold` complete.

    Pets and plan items count only from the day they were added, so a new pet or a new
    meal plan doesn't reset an existing streak. Uses a handful of queries in total."""
    if not pets:
        return 0
    today = today or local_today()
    since = today - timedelta(days=max_days)
    by_day = _logs_by_day([p.id for p in pets], since)
    plans = {p.id: load_plan(p) for p in pets}
    first_log = min(by_day) if by_day else today

    def good(d):
        done = by_day.get(d, {})
        ratios = [completion_ratio(p, d, done, plans[p.id]) for p in pets]
        ratios = [r for r in ratios if r is not None]
        return bool(ratios) and all(r >= threshold for r in ratios)

    count = 0
    d = today
    if not good(d):
        d = today - timedelta(days=1)
    while count < max_days and d >= max(since, first_log) and good(d):
        count += 1
        d -= timedelta(days=1)
    return count


def week_history(pet, days=7, today=None):
    """[(date, pct or None)] for the last `days` days (oldest first); None before the pet was added."""
    today = today or local_today()
    start = today - timedelta(days=days - 1)
    by_day = _logs_by_day([pet.id], start)
    plan = load_plan(pet)
    out = []
    for i in range(days):
        d = start + timedelta(days=i)
        r = completion_ratio(pet, d, by_day.get(d, {}), plan)
        out.append((d, None if r is None else int(round(100 * r))))
    return out


# ---------------------------------------------------------------------------
# Age & life stage
# ---------------------------------------------------------------------------

def human_age(pet):
    """Approximate age in human years. Returns int or None."""
    yrs = pet.age_years
    if yrs is None:
        return None
    sp = pet.species
    if sp == 'Dog':
        per_year = {'Small': 4, 'Medium': 5, 'Large': 6, 'Giant': 7}.get(pet.size or 'Medium', 5)
        if yrs <= 1:
            return round(15 * yrs)
        if yrs <= 2:
            return round(15 + 9 * (yrs - 1))
        return round(24 + per_year * (yrs - 2))
    if sp == 'Cat':
        if yrs <= 1:
            return round(15 * yrs)
        if yrs <= 2:
            return round(15 + 9 * (yrs - 1))
        return round(24 + 4 * (yrs - 2))
    if sp == 'Rabbit':
        if yrs <= 1:
            return round(21 * yrs)
        return round(21 + 6 * (yrs - 1))
    return None


def life_stage(pet):
    yrs = pet.age_years
    if yrs is None:
        return None
    sp = pet.species
    if sp == 'Dog':
        senior_at = {'Small': 9, 'Medium': 8, 'Large': 7, 'Giant': 6}.get(pet.size or 'Medium', 8)
        young, young_label = (1.5 if pet.size in ('Large', 'Giant') else 1), 'Puppy'
    elif sp == 'Cat':
        senior_at, young, young_label = 11, 1, 'Kitten'
    elif sp == 'Rabbit':
        senior_at, young, young_label = 6, 0.5, 'Kit'
    else:
        return None
    if yrs < young:
        return young_label
    if yrs >= senior_at:
        return 'Senior'
    if yrs >= senior_at * 0.75:
        return 'Mature adult'
    return 'Adult'


STAGE_TIPS = {
    'Puppy': ['Socialise gently with new people, sounds and surfaces before 16 weeks.',
              'Finish the full vaccine course before busy dog parks.'],
    'Kitten': ['Start handling paws, ears and mouth now — vet visits get much easier.',
               'Plan spay/neuter with your vet around 4-6 months.'],
    'Kit': ['Introduce greens slowly, one at a time, from about 12 weeks.'],
    'Adult': ['Yearly wellness exam and dental check keep small problems small.',
              'Keep them lean: you should feel ribs easily under a thin layer of fat.'],
    'Mature adult': ['Ask your vet about baseline blood work — it makes later changes easy to spot.'],
    'Senior': ['Book wellness checks every 6 months; seniors hide pain well.',
               'Watch for drinking more, weight loss, stiffness or night-time restlessness.',
               'Non-slip rugs and ramps protect older joints.'],
}


# ---------------------------------------------------------------------------
# Weight
# ---------------------------------------------------------------------------

def weight_series(pet):
    logs = WeightLog.query.filter_by(pet_id=pet.id).order_by(WeightLog.logged_on).all()
    return [(l.logged_on, l.weight_kg) for l in logs]


def weight_trend(pet):
    """Return dict with change over ~90 days, or None."""
    series = weight_series(pet)
    if len(series) < 2:
        return None
    latest_day, latest = series[-1]
    cutoff = latest_day - timedelta(days=90)
    base_day, base = series[0]
    for d, w in series:
        if d >= cutoff:
            base_day, base = d, w
            break
    if base_day == latest_day:
        base_day, base = series[-2]
    change = latest - base
    pct = 100 * change / base if base else 0
    return {'from': base, 'to': latest, 'change': round(change, 2), 'pct': round(pct, 1),
            'days': (latest_day - base_day).days}


def weight_chart(pet, width=560, height=180, pad=28):
    """Precompute SVG polyline points for a small weight chart."""
    series = weight_series(pet)
    if len(series) < 2:
        return None
    days = [(d - series[0][0]).days for d, _ in series]
    ws = [w for _, w in series]
    lo, hi = min(ws), max(ws)
    spread = max(hi - lo, max(hi * 0.04, 0.2))
    lo -= spread * 0.25
    hi += spread * 0.25
    span = max(days[-1], 1)
    pts = []
    for dx, w in zip(days, ws):
        x = pad + (width - 2 * pad) * dx / span
        y = pad + (height - 2 * pad) * (1 - (w - lo) / (hi - lo))
        pts.append((round(x, 1), round(y, 1)))
    labels = [{'x': x, 'y': y, 'w': w, 'd': d.strftime('%d %b')} for (x, y), (d, w) in zip(pts, series)]
    area = f"{pts[0][0]},{height - pad} " + ' '.join(f'{x},{y}' for x, y in pts) + f" {pts[-1][0]},{height - pad}"
    return {'points': ' '.join(f'{x},{y}' for x, y in pts), 'area': area, 'labels': labels,
            'width': width, 'height': height, 'pad': pad,
            'lo': round(lo, 1), 'hi': round(hi, 1)}


# ---------------------------------------------------------------------------
# Wellness score
# ---------------------------------------------------------------------------

VET_RECORD_TYPES = ('Vaccination', 'Checkup', 'Surgery', 'Dental', 'Test')


def current_meds(pet, today=None):
    """Medicines being given now: active, already started, not yet ended."""
    today = today or local_today()
    return [m for m in Medication.query.filter_by(pet_id=pet.id).all()
            if m.is_active and (not m.start_date or m.start_date <= today) and (not m.end_date or m.end_date >= today)]


WEEKLY_ACTIVITY_TARGET = {'Dog': 300, 'Cat': 90, 'Rabbit': 120}


def wellness(pet, today=None):
    """Score 0-100 with a transparent breakdown and suggested actions."""
    today = today or local_today()
    parts = []
    actions = []

    # 1. Vaccinations (25)
    vaccs = Vaccination.query.filter_by(pet_id=pet.id).all()
    if not vaccs:
        v_score, v_note = 8, 'No vaccinations recorded yet'
        actions.append(('💉', 'Add vaccination history', 'So we can remind you before boosters are due.', 'health'))
    else:
        # Only the latest record per vaccine counts
        latest = {}
        for v in vaccs:
            k = (v.vaccine_name or '').strip().lower()
            if k not in latest or (v.administered_date or date.min) > (latest[k].administered_date or date.min):
                latest[k] = v
        overdue = [v for v in latest.values() if v.next_booster_date and v.next_booster_date < today]
        soon = [v for v in latest.values() if v.next_booster_date and today <= v.next_booster_date <= today + timedelta(days=30)]
        if overdue:
            v_score = 6
            v_note = _t('Overdue: %(names)s', names=', '.join(v.vaccine_name for v in overdue))
            actions.append(('💉', _t('Book %(vaccine)s booster', vaccine=overdue[0].vaccine_name),
                            _t('It was due %(date)s.', date=overdue[0].next_booster_date.strftime('%d %b %Y')), 'health'))
        elif soon:
            v_score = 22
            v_note = _t('%(vaccine)s booster due %(date)s', vaccine=soon[0].vaccine_name, date=soon[0].next_booster_date.strftime('%d %b'))
            actions.append(('📅', _t('Schedule %(vaccine)s booster', vaccine=soon[0].vaccine_name),
                            _t('Due in %(n)s days.', n=(soon[0].next_booster_date - today).days), 'health'))
        else:
            v_score, v_note = 25, 'All vaccinations current'
    parts.append({'label': 'Vaccinations', 'score': v_score, 'max': 25, 'note': v_note})

    # 2. Routine consistency over the last 7 days (25)
    hist = week_history(pet, 7, today)                     # shown in the chart (includes today)
    hist_past = week_history(pet, 8, today)[:-1]           # the 7 completed days before today
    past = [p for d, p in hist_past if p is not None] or [hist[-1][1] or 0]
    avg = sum(past) / len(past)
    r_score = round(25 * avg / 100)
    parts.append({'label': 'Daily routine', 'score': r_score, 'max': 25,
                  'note': _t('%(pct)s%% of routine tasks done over the past week', pct=round(avg))})
    if avg < 60:
        actions.append(('✅', 'Tick off today\'s routine', 'Consistency is the single biggest wellness lever.', 'today'))

    # 3. Activity (20)
    target = WEEKLY_ACTIVITY_TARGET.get(pet.species)
    if target:
        week_ago = today - timedelta(days=7)
        acts = PetActivity.query.filter(PetActivity.pet_id == pet.id, PetActivity.activity_date > week_ago,
                                        PetActivity.activity_date <= today).all()   # future entries don't count
        minutes = sum(a.duration_minutes or 0 for a in acts)
        a_score = round(20 * min(1, minutes / target))
        parts.append({'label': 'Activity', 'score': a_score, 'max': 20,
                      'note': _t('%(m)s of %(t)s active minutes this week', m=minutes, t=target)})
        if minutes < target * 0.6:
            actions.append(('🏃', _t('Log more activity'), _t('%(n)s more minutes this week hits the target.', n=target - minutes), 'activity'))
    else:
        # No standard target for this species: leave the factor out instead of inventing a score.
        parts.append({'label': 'Activity', 'score': 0, 'max': 0, 'applicable': False,
                      'note': 'No standard target for this species'})

    # 4. Vet check in the last 12 months (15)
    year_ago = datetime.combine(today - timedelta(days=365), datetime.min.time())
    now = datetime.combine(today, datetime.max.time())
    # Only records that mean a vet actually saw the pet count — not owner notes like "Illness"/"Other".
    recent_visit = Appointment.query.filter(Appointment.pet_id == pet.id, Appointment.status == 'completed',
                                            Appointment.date >= year_ago, Appointment.date <= now).first() \
        or HealthRecord.query.filter(HealthRecord.pet_id == pet.id, HealthRecord.date >= year_ago,
                                     HealthRecord.date <= now,
                                     HealthRecord.record_type.in_(VET_RECORD_TYPES)).first() \
        or Vaccination.query.filter(Vaccination.pet_id == pet.id,
                                    Vaccination.administered_date >= today - timedelta(days=365),
                                    Vaccination.administered_date <= today).first()
    upcoming_visit = Appointment.query.filter(Appointment.pet_id == pet.id, Appointment.status == 'scheduled',
                                              Appointment.date >= datetime.combine(today, datetime.min.time())).first()
    if recent_visit:
        c_score, c_note = 15, 'Seen by a vet in the last 12 months'
    elif upcoming_visit:
        c_score, c_note = 12, 'Vet visit booked'
    else:
        c_score, c_note = 3, 'No vet visit in the last 12 months'
        actions.append(('🩺', 'Book a yearly wellness exam', 'Most problems are cheaper caught early.', 'appointments'))
    parts.append({'label': 'Vet check-ups', 'score': c_score, 'max': 15, 'note': c_note})

    # 5. Weight tracking (15)
    series = weight_series(pet)
    trend = weight_trend(pet)
    if not series:
        w_score, w_note = 3, 'No weigh-ins yet'
        actions.append(('⚖️', 'Log a weigh-in', 'Monthly weights reveal problems months before you can see them.', 'weight'))
    else:
        last_day = series[-1][0]
        w_score = 10 if (today - last_day).days <= 45 else 5
        w_note = _t('Last weighed %(date)s', date=last_day.strftime('%d %b'))
        growing = life_stage(pet) in ('Puppy', 'Kitten', 'Kit')
        if trend and abs(trend['pct']) >= 10 and not (growing and trend['pct'] > 0):
            w_note += f' · {trend["pct"]:+g}% in {trend["days"]} days'
            actions.append(('⚠️', _t('Discuss weight change with your vet'),
                            _t('%(pct)s%% in %(days)s days is more than normal drift.', pct=f'{trend["pct"]:+g}', days=trend['days']), 'weight'))
        else:
            w_score += 5
        if (today - last_day).days > 45:
            actions.append(('⚖️', _t('Time for a weigh-in'), _t('Last one was %(n)s days ago.', n=(today - last_day).days), 'weight'))
    parts.append({'label': 'Weight tracking', 'score': w_score, 'max': 15, 'note': w_note})

    # Daily check-in patterns and medication refills jump to the front of the queue
    from app.services import insights  # local import: insights imports this module
    for al in insights.checkin_alerts(pet, today):
        actions.insert(0, (al['icon'], al['title'], al['detail'], 'checkin'))
    for m in Medication.query.filter_by(pet_id=pet.id, is_active=True).all():
        st = insights.refill_status(m, today)
        if st and st['level'] in ('urgent', 'soon') and st['runs_out']:
            when = _t('today') if st['days_left'] == 0 else _t('in %(n)s days', n=st['days_left'])
            actions.insert(0, ('💊', _t('Refill %(name)s', name=m.name), _t('Runs out %(when)s (%(date)s).', when=when, date=st['runs_out'].strftime('%d %b')), 'routine'))
    if not insights.checkin_today(pet, today) and len(actions) < 4:
        actions.append(('🩺', 'Do today\'s 10-second check-in', 'Appetite, energy and poop — patterns catch problems early.', 'today'))

    # Passport completeness is a nudge, not part of the score
    if not (pet.vet_phone and pet.emergency_phone):
        actions.append(('🪪', 'Finish the pet passport', 'Add vet & emergency contacts so sitters and finders can reach help.', 'passport'))

    applicable = [p for p in parts if p.get('applicable', True)]
    max_total = sum(p['max'] for p in applicable) or 1
    total = round(100 * sum(p['score'] for p in applicable) / max_total)   # rescaled if a factor doesn't apply
    if total >= 85:
        grade, mood = 'Thriving', '🌟'
    elif total >= 70:
        grade, mood = 'Doing well', '😊'
    elif total >= 50:
        grade, mood = 'Needs attention', '🙂'
    else:
        grade, mood = 'Let\'s catch up', '🤗'
    return {'score': total, 'grade': grade, 'mood': mood, 'parts': parts, 'actions': actions[:4], 'history': hist,
            'history_past': hist_past}


# ---------------------------------------------------------------------------
# Upcoming events (across pets)
# ---------------------------------------------------------------------------

def upcoming(pets, user_id, days=21, today=None):
    today = today or local_today()
    horizon = today + timedelta(days=days)
    pet_ids = [p.id for p in pets]
    by_id = {p.id: p for p in pets}
    items = []
    if not pet_ids:
        return items
    start_dt = datetime.combine(today, datetime.min.time())
    end_dt = datetime.combine(horizon, datetime.max.time())
    for a in Appointment.query.filter(Appointment.pet_id.in_(pet_ids), Appointment.status == 'scheduled',
                                      Appointment.date >= start_dt, Appointment.date <= end_dt).all():
        items.append({'date': a.date.date(), 'time': a.date.strftime('%H:%M'), 'icon': '🩺',
                      'title': a.title, 'sub': a.clinic_name or a.appointment_type or '', 'pet': by_id[a.pet_id]})
    for v in Vaccination.query.filter(Vaccination.pet_id.in_(pet_ids), Vaccination.next_booster_date != None,  # noqa: E711
                                      Vaccination.next_booster_date <= horizon).all():
        # skip boosters already superseded by a newer shot of the same vaccine
        newer = Vaccination.query.filter(Vaccination.pet_id == v.pet_id, Vaccination.vaccine_name == v.vaccine_name,
                                         Vaccination.administered_date > v.administered_date).first()
        if newer:
            continue
        items.append({'date': v.next_booster_date, 'time': None, 'icon': '💉',
                      'title': _t('%(vaccine)s booster', vaccine=v.vaccine_name), 'sub': _t('Overdue') if v.next_booster_date < today else _t('Due'),
                      'pet': by_id[v.pet_id], 'overdue': v.next_booster_date < today})
    for r in Reminder.query.filter(Reminder.pet_id.in_(pet_ids), Reminder.user_id == user_id,
                                   Reminder.is_completed == False,  # noqa: E712
                                   Reminder.reminder_date > today, Reminder.reminder_date <= horizon).all():
        items.append({'date': r.reminder_date, 'time': r.reminder_time.strftime('%H:%M') if r.reminder_time else None,
                      'icon': r.get_emoji, 'title': r.title, 'sub': r.description or '', 'pet': by_id[r.pet_id]})
    for p in pets:
        if p.birthdate:
            def _bday(year):
                if p.birthdate.month == 2 and p.birthdate.day == 29:
                    return date(year, 2, calendar.monthrange(year, 2)[1])   # 29th in leap years, else 28th
                return p.birthdate.replace(year=year)
            bday = _bday(today.year)
            if bday < today:
                bday = _bday(today.year + 1)
            if bday <= horizon:
                turning = bday.year - p.birthdate.year
                items.append({'date': bday, 'time': None, 'icon': '🎂', 'title': _t('%(name)s turns %(n)s!', name=p.name, n=turning),
                              'sub': _t('Birthday'), 'pet': p})
    from app.services import insights
    for w in insights.refill_warnings(pets, today):
        if w['runs_out'] <= horizon:
            items.append({'date': w['runs_out'], 'time': None, 'icon': '💊', 'title': _t('%(name)s runs out', name=w['med'].name),
                          'sub': _t('%(n)s doses left', n=f'{w["remaining"]:g}'), 'pet': w['pet'], 'overdue': w['level'] == 'urgent'})
    items.sort(key=lambda i: (i['date'], i['time'] or ''))
    return items


def relative_day(d, today=None):
    today = today or local_today()
    delta = (d - today).days
    if delta == 0:
        return 'Today'
    if delta == 1:
        return 'Tomorrow'
    if delta == -1:
        return 'Yesterday'
    if delta < 0:
        return f'{-delta} days ago'
    if delta < 7:
        return d.strftime('%A')
    return d.strftime('%d %b')


def greeting(now=None):
    h = (now or local_now()).hour
    if h < 5:
        return 'Up late'
    if h < 12:
        return 'Good morning'
    if h < 18:
        return 'Good afternoon'
    return 'Good evening'


def allergies_for(pet):
    order = {'severe': 0, 'moderate': 1, 'mild': 2}
    return sorted(Allergy.query.filter_by(pet_id=pet.id).all(), key=lambda a: order.get((a.severity or '').lower(), 3))
