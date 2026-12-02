"""Second-wave insights: daily check-in patterns, medication refills, nutrition,
achievements and the calendar (ICS) feed. Plain rules, no external services."""
from datetime import date, datetime, timedelta

from app.models.care import CareLog, WeightLog, HealthCheckin, VetQuestion
from app.models.medication import Medication, FeedingSchedule
from app.models.vaccination import Vaccination
from app.models.appointment import Appointment
from app.models.reminder import Reminder
from app.models.activity import PetActivity
from app.services import care_engine as ce
from app.services.care_engine import _t
from app.timeutil import local_today, local_now, app_tz, local_to_utc  # noqa: F401

# ---------------------------------------------------------------------------
# Daily check-ins
# ---------------------------------------------------------------------------

APPETITE = {1: ('😕', 'Picky / low'), 2: ('😋', 'Normal'), 3: ('🤤', 'Extra hungry')}
ENERGY = {1: ('😴', 'Low'), 2: ('🙂', 'Normal'), 3: ('⚡', 'Bouncy')}
STOOL = {'normal': ('✅', 'Normal'), 'soft': ('🟡', 'Soft'), 'diarrhoea': ('🔴', 'Diarrhoea'),
         'hard': ('🟤', 'Hard / straining'), 'none': ('⭕', 'None seen')}


def checkin_today(pet, day=None):
    return HealthCheckin.query.filter_by(pet_id=pet.id, checkin_date=day or local_today()).first()


def checkin_grid(pet, days=14, today=None):
    """[(date, HealthCheckin|None)] oldest first."""
    today = today or local_today()
    start = today - timedelta(days=days - 1)
    rows = {c.checkin_date: c for c in HealthCheckin.query.filter(
        HealthCheckin.pet_id == pet.id, HealthCheckin.checkin_date >= start).all()}
    return [(start + timedelta(days=i), rows.get(start + timedelta(days=i))) for i in range(days)]


def cell_tone(c):
    """Heatmap colour: good / meh / bad / partial (some rows left blank) / empty."""
    if not c:
        return 'empty'
    observed = [v for v in (c.appetite, c.energy, c.stool) if v is not None]
    if not observed and not c.vomited:
        return 'empty'
    bad = (c.appetite == 1) + (c.energy == 1) + (c.stool == 'diarrhoea') + bool(c.vomited)
    meh = c.stool in ('soft', 'hard', 'none')
    if bad >= 2:
        return 'bad'
    if bad == 1 or meh:
        return 'meh'
    return 'good' if len(observed) == 3 else 'partial'


def is_noisy(checkins):
    """True when answers swing between extremes day after day — a sign of random tapping
    rather than real observation. Needs at least 4 days of data."""
    rows = sorted(checkins, key=lambda c: c.checkin_date)
    if len(rows) < 4:
        return False
    swings = 0
    for a, b in zip(rows, rows[1:]):
        if (b.checkin_date - a.checkin_date).days != 1:
            continue
        for f in ('appetite', 'energy'):
            x, y = getattr(a, f), getattr(b, f)
            if x and y and abs(x - y) == 2:      # low <-> high overnight
                swings += 1
    return swings >= 3


def checkin_alerts(pet, today=None):
    """Spot worrying patterns in the last week of check-ins.

    Guard-rails against careless input:
    - one-off answers never alert (patterns need repeats), except the small-herbivore rule;
    - if appetite/energy answers swing wildly day to day, those two signals are not used and a
      data-quality note is shown — but stool, vomiting and the urgent rabbit rule always run,
      because hiding a real emergency is worse than a false alarm.
    All text goes through gettext so JSON responses come back in the user's language."""
    today = today or local_today()
    recent = HealthCheckin.query.filter(HealthCheckin.pet_id == pet.id,
                                        HealthCheckin.checkin_date > today - timedelta(days=7)) \
        .order_by(HealthCheckin.checkin_date.desc()).all()
    noisy = is_noisy(recent)
    last2 = [c for c in recent if c.checkin_date > today - timedelta(days=2)]
    last3 = [c for c in recent if c.checkin_date > today - timedelta(days=3)]
    last5 = [c for c in recent if c.checkin_date > today - timedelta(days=5)]
    small_herbivore = pet.species in ('Rabbit', 'Guinea Pig')
    alerts = []

    def add(level, icon, title, detail, key=None, rows=()):
        # key + since identify the episode, so the owner can record what happened afterwards
        alerts.append({'level': level, 'icon': icon, 'title': title, 'detail': detail, 'key': key,
                       'since': min((c.checkin_date for c in rows), default=None)})

    # Small herbivores: any recent day (today or yesterday) of not eating / no droppings is urgent.
    latest = last2[0] if last2 else None
    if small_herbivore and latest and (latest.appetite == 1 or latest.stool == 'none'):
        when = _t('today') if latest.checkin_date == today else _t('yesterday')
        add('urgent', '🚨', _t('%(name)s was eating less or not pooping %(when)s', name=pet.name, when=when),
            _t('In rabbits and guinea pigs this can mean GI stasis, which gets serious within hours. Call your vet today.'),
            'herbivore', [latest])
    if not noisy:
        low_app = [c for c in last3 if c.appetite == 1]
        if len(low_app) >= 2 and not small_herbivore:
            add('warn', '🍽️', _t("%(name)s's appetite has been low %(n)s of the last 3 days", name=pet.name, n=len(low_app)),
                _t('A dip that lasts more than a day or two is worth a call to your vet, especially with any other change.'),
                'appetite', low_app)
        low_en = [c for c in last5 if c.energy == 1]
        if len(low_en) >= 3:
            add('warn', '😴', _t('Low energy on %(n)s of the last 5 days', n=len(low_en)),
                _t('Persistent tiredness can be pain, fever or something internal. Note anything else unusual and check with your vet.'),
                'energy', low_en)
    loose = [c for c in last3 if c.stool == 'diarrhoea']
    if len(loose) >= 2:
        add('warn', '💩', _t('Diarrhoea for 2+ days'),
            _t('Keep water available and see a vet if it continues, contains blood, or comes with vomiting or lethargy.'),
            'stool', loose)
    vom = [c for c in recent if c.vomited]
    if len(vom) >= 2:
        add('warn', '🤢', _t('Vomited on %(n)s days this week', n=len(vom)),
            _t('Repeated vomiting is a reason to book a check-up. Write down timing and what came up.'),
            'vomit', vom)
    if noisy:
        add('watch', '🤔', _t('Mixed signals this week'),
            _t("%(name)s's appetite and energy answers swing between extremes day to day, so PawPal isn't reading "
               "patterns from them. Tap only what you actually saw — leaving a row blank is fine.", name=pet.name))
    return alerts


def checkin_streak(pet, today=None):
    today = today or local_today()
    days = {c.checkin_date for c in HealthCheckin.query.filter(
        HealthCheckin.pet_id == pet.id, HealthCheckin.checkin_date > today - timedelta(days=400)).all()}
    d = today if today in days else today - timedelta(days=1)
    n = 0
    while d in days:
        n += 1
        d -= timedelta(days=1)
    return n


# ---------------------------------------------------------------------------
# Medication refills
# ---------------------------------------------------------------------------

def daily_dose_rate(med):
    sch = ce.parse_schedule(med.frequency)
    every = {'daily': 1, 'prn': 0, 'every_n_days': sch['every'], 'weekdays': 7 / max(1, len(sch['weekdays'] or (1,))),
             'every_n_weeks': 7 * sch['every'], 'every_n_months': 30.4 * sch['every']}[sch['kind']]
    return sch['per_dose_day'] / every if every else 0


def refill_status(med, today=None, horizon=400):
    """Remaining doses and run-out date, counting the doses actually scheduled each day
    (so weekly/monthly medicines don't show fractions). None if supply isn't tracked."""
    today = today or local_today()
    if med.supply_doses is None or not med.is_active:
        return None
    counted = med.supply_counted_on or today
    used = sum(ce._med_due_on(med, counted + timedelta(days=i)) for i in range(max(0, (today - counted).days)))
    remaining = max(0, int(round(med.supply_doses)) - used)
    if ce.parse_schedule(med.frequency)['kind'] == 'prn':
        return {'remaining': remaining, 'days_left': None, 'runs_out': None, 'level': 'ok', 'covers_course': False}
    left, days_left = remaining, None
    for i in range(horizon):
        day = today + timedelta(days=i)
        if med.end_date and day > med.end_date:
            break
        left -= ce._med_due_on(med, day)
        if left < 0:
            days_left = i
            break
    if days_left is None:   # enough to finish the course (or for longer than the horizon)
        return {'remaining': remaining, 'days_left': None, 'runs_out': None, 'level': 'ok', 'covers_course': True}
    runs_out = today + timedelta(days=days_left)
    level = 'urgent' if days_left <= 3 else 'soon' if days_left <= 10 else 'ok'
    return {'remaining': remaining, 'days_left': days_left, 'runs_out': runs_out, 'level': level, 'covers_course': False}


def refill_warnings(pets, today=None):
    out = []
    for p in pets:
        for m in Medication.query.filter_by(pet_id=p.id, is_active=True).all():
            st = refill_status(m, today)
            if st and st['level'] in ('urgent', 'soon') and st['runs_out']:
                out.append({'pet': p, 'med': m, **st})
    return sorted(out, key=lambda x: x['days_left'])


# ---------------------------------------------------------------------------
# Nutrition
# ---------------------------------------------------------------------------

def nutrition(pet):
    """Daily calorie target (MER) using RER = 70 × kg^0.75 and standard life-stage factors."""
    w = pet.weight
    if not w or pet.species not in ('Dog', 'Cat'):
        return None
    yrs = pet.age_years
    bcs = pet.body_condition
    ideal = w
    if bcs and bcs >= 6:
        ideal = round(w / (1 + 0.1 * (bcs - 5)), 1)   # each BCS point above 5 ≈ 10% overweight
    elif bcs and bcs <= 3:
        # aim no higher than +20% at a time; very thin pets need a vet check before feeding up
        ideal = round(min(w / (1 - 0.1 * (5 - bcs)), w * 1.2), 1)
    vet_first = bool(bcs and bcs <= 2)
    goal = 'maintain'
    if bcs and bcs >= 6:
        goal = 'lose'
    elif bcs and bcs <= 3:
        goal = 'gain'
    rer = 70 * (ideal ** 0.75)
    act = pet.activity_level or 'normal'
    if pet.species == 'Dog':
        if yrs is not None and yrs < 0.33:
            f, why = 3.0, 'puppy under 4 months'
        elif yrs is not None and yrs < 1:
            f, why = 2.0, 'growing puppy'
        elif goal == 'lose':
            f, why = 1.0, 'weight-loss plan (at ideal weight)'
        elif goal == 'gain':
            f, why = 1.8, 'weight gain'
        elif act == 'working':
            f, why = 3.0, 'working dog'
        elif act == 'high':
            f, why = 2.0, 'very active'
        elif act == 'low' or ce.life_stage(pet) == 'Senior':
            f, why = 1.4, 'senior / low activity'
        elif pet.neutered is False:
            f, why = 1.8, 'intact adult'
        else:   # desexed, or unknown — assume desexed rather than risk overfeeding
            f, why = 1.6, 'neutered adult' if pet.neutered else 'adult (desexed status unknown — assumed desexed)'
    else:
        if yrs is not None and yrs < 1:
            f, why = 2.5, 'growing kitten'
        elif goal == 'lose':
            f, why = 0.8, 'weight-loss plan (at ideal weight)'
        elif goal == 'gain':
            f, why = 1.4, 'weight gain'
        elif act == 'low':
            f, why = 1.0, 'indoor / low activity'
        elif pet.neutered is False:
            f, why = 1.4, 'intact adult'
        else:
            f, why = 1.2, 'neutered adult' if pet.neutered else 'adult (desexed status unknown — assumed desexed)'
    mer = rer * f
    treats = mer * 0.10
    meals = 0
    for fs in FeedingSchedule.query.filter_by(pet_id=pet.id).all():
        meals += len([t for t in (fs.time_1, fs.time_2, fs.time_3) if t]) or 1
    meals = meals or 2
    portion = None
    if pet.food_kcal and pet.food_kcal > 0:
        units_day = (mer - treats) / pet.food_kcal
        portion = {'per_day': round(units_day, 2), 'per_meal': round(units_day / meals, 2),
                   'unit': pet.food_unit or 'cup', 'meals': meals}
        if (pet.food_unit or '') == '100g':
            portion['grams_day'] = round(units_day * 100)
            portion['grams_meal'] = round(units_day * 100 / meals)
    return {'rer': round(rer), 'mer': round(mer), 'factor': f, 'why': why, 'treats': round(treats),
            'ideal': ideal, 'goal': goal, 'portion': portion, 'weight': w, 'bcs': bcs, 'vet_first': vet_first}


BCS_LABELS = {1: 'Emaciated', 2: 'Very thin', 3: 'Thin', 4: 'Lean (ideal)', 5: 'Ideal', 6: 'Slightly heavy',
              7: 'Overweight', 8: 'Obese', 9: 'Severely obese'}


# ---------------------------------------------------------------------------
# Achievements
# ---------------------------------------------------------------------------

def achievements(user, pets, streak=None):
    pet_ids = [p.id for p in pets] or [-1]
    if streak is None:
        streak = ce.streak(pets) if pets else 0
    ticks = CareLog.query.filter(CareLog.pet_id.in_(pet_ids)).count()
    sitter = CareLog.query.filter(CareLog.pet_id.in_(pet_ids), CareLog.done_by != user.username).first()
    max_weighins = max([WeightLog.query.filter_by(pet_id=p.id).count() for p in pets] or [0])
    max_checkins = max([HealthCheckin.query.filter_by(pet_id=p.id).count() for p in pets] or [0])
    acts = PetActivity.query.filter(PetActivity.pet_id.in_(pet_ids)).count()
    questions = VetQuestion.query.filter(VetQuestion.pet_id.in_(pet_ids)).count()
    passport = any(p.vet_phone and p.emergency_phone and p.temperament for p in pets)
    today = local_today()
    protected = bool(pets) and all(
        Vaccination.query.filter_by(pet_id=p.id).first() is not None for p in pets if p.species in ('Dog', 'Cat')) \
        and not any(_has_overdue(p, today) for p in pets)

    def b(icon, name, desc, value, goal):
        return {'icon': icon, 'name': name, 'desc': desc, 'earned': value >= goal,
                'progress': min(100, int(100 * value / goal)) if goal else 100, 'value': min(value, goal), 'goal': goal}

    return [
        b('✅', 'First tick', 'Complete your first care task', ticks, 1),
        b('🔥', 'On a roll', 'Reach a 3-day streak', streak, 3),
        b('🗓️', 'Week warrior', 'Reach a 7-day streak', streak, 7),
        b('🏆', 'Unstoppable', 'Reach a 30-day streak', streak, 30),
        b('💯', 'Century', 'Tick off 100 care tasks', ticks, 100),
        b('🩺', 'Daily detective', 'Log 7 health check-ins for a pet', max_checkins, 7),
        b('⚖️', 'Weight watcher', 'Log 3 weigh-ins for a pet', max_weighins, 3),
        b('🏃', 'Adventurer', 'Log 10 activities', acts, 10),
        b('🪪', 'Passport pro', 'Add vet, emergency contact and temperament', int(passport), 1),
        b('💉', 'Fully protected', 'Every dog & cat has vaccines on record, none overdue', int(protected), 1),
        b('🧳', 'Trusted sitter', 'A sitter ticked a task using your sitter link', int(bool(sitter)), 1),
        b('📝', 'Prepared owner', 'Write a question for your next vet visit', questions, 1),
    ]


def _has_overdue(pet, today):
    latest = {}
    for v in Vaccination.query.filter_by(pet_id=pet.id).all():
        k = (v.vaccine_name or '').lower()
        if k not in latest or v.administered_date > latest[k].administered_date:
            latest[k] = v
    return any(v.next_booster_date and v.next_booster_date < today for v in latest.values())


# ---------------------------------------------------------------------------
# Calendar feed (RFC 5545)
# ---------------------------------------------------------------------------

def _esc(text):
    text = (text or '').replace('\r\n', '\n').replace('\r', '\n')   # no bare CRs inside a property
    return text.replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,').replace('\n', '\\n')


def _fold(line):
    out, b = [], line.encode('utf-8')
    while len(b) > 74:
        cut = 74
        while (b[cut] & 0xC0) == 0x80:   # don't split a UTF-8 character
            cut -= 1
        out.append(b[:cut].decode('utf-8'))
        b = b' ' + b[cut:]
    out.append(b.decode('utf-8'))
    return '\r\n'.join(out)


def ics_feed(user, pets, host='pawpal'):
    today = local_today()
    stamp = datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//PawPal//Pet care//EN', 'CALSCALE:GREGORIAN',
             'METHOD:PUBLISH', f'X-WR-CALNAME:{_esc("PawPal · " + user.username + "’s pets")}',
             'X-PUBLISHED-TTL:PT6H', 'REFRESH-INTERVAL;VALUE=DURATION:PT6H']
    if app_tz() is not None:
        # timed events are written in the app's local time; tell calendar apps which zone that is
        lines.append(f'X-WR-TIMEZONE:{app_tz().key}')

    def event(uid, summary, start, end=None, all_day=True, desc='', rrule=None, alarm_days=None):
        lines.append('BEGIN:VEVENT')
        lines.append(f'UID:{uid}@{host}')
        lines.append(f'DTSTAMP:{stamp}')
        if all_day:
            lines.append(f'DTSTART;VALUE=DATE:{start.strftime("%Y%m%d")}')
            lines.append(f'DTEND;VALUE=DATE:{(start + timedelta(days=1)).strftime("%Y%m%d")}')
        else:
            end = end or start + timedelta(minutes=30)
            if app_tz() is not None:
                # fixed instants: convert the app's local time to UTC ("Z"), so every calendar shows the right hour
                lines.append(f'DTSTART:{local_to_utc(start).strftime("%Y%m%dT%H%M%SZ")}')
                lines.append(f'DTEND:{local_to_utc(end).strftime("%Y%m%dT%H%M%SZ")}')
            else:
                lines.append(f'DTSTART:{start.strftime("%Y%m%dT%H%M%S")}')
                lines.append(f'DTEND:{end.strftime("%Y%m%dT%H%M%S")}')
        lines.append(f'SUMMARY:{_esc(summary)}')
        if desc:
            lines.append(f'DESCRIPTION:{_esc(desc)}')
        if rrule:
            lines.append(f'RRULE:{rrule}')
        if alarm_days is not None:
            lines.extend(['BEGIN:VALARM', 'ACTION:DISPLAY', f'DESCRIPTION:{_esc(summary)}',
                          f'TRIGGER:-P{alarm_days}D' if alarm_days else 'TRIGGER:-PT1H', 'END:VALARM'])
        lines.append('END:VEVENT')

    horizon_past = datetime.combine(today - timedelta(days=60), datetime.min.time())
    for p in pets:
        for a in Appointment.query.filter(Appointment.pet_id == p.id, Appointment.status != 'cancelled',
                                          Appointment.date >= horizon_past).all():
            event(f'appt-{a.id}', f'🩺 {p.name}: {a.title}', a.date,
                  a.date + timedelta(minutes=a.duration or 30), all_day=False,
                  desc=' · '.join(x for x in (a.clinic_name, a.clinic_phone, a.clinic_address) if x), alarm_days=0)
        latest = {}
        for v in Vaccination.query.filter_by(pet_id=p.id).all():
            k = (v.vaccine_name or '').lower()
            if k not in latest or v.administered_date > latest[k].administered_date:
                latest[k] = v
        for v in latest.values():
            if v.next_booster_date:
                event(f'vacc-{v.id}', f'💉 {p.name}: {v.vaccine_name} booster due', v.next_booster_date,
                      desc=f'Last given {v.administered_date:%d %b %Y}', alarm_days=7)
        for m in Medication.query.filter_by(pet_id=p.id, is_active=True).all():
            st = refill_status(m, today)
            if st and st['runs_out'] and not st['covers_course']:
                event(f'refill-{m.id}-{st["runs_out"]:%Y%m%d}', f'💊 {p.name}: {m.name} runs out',
                      st['runs_out'], desc='Order a refill a few days before.', alarm_days=5)
            if m.end_date and m.end_date >= today:
                event(f'medend-{m.id}', f'💊 {p.name}: last day of {m.name}', m.end_date)
        for r in Reminder.query.filter(Reminder.pet_id == p.id, Reminder.user_id == user.id,
                                       Reminder.is_completed == False,  # noqa: E712
                                       Reminder.reminder_date >= today - timedelta(days=7)).all():
            if r.reminder_time:      # keep the time the owner chose, with an alert
                at = datetime.combine(r.reminder_date, r.reminder_time)
                event(f'rem-{r.id}', f'{r.get_emoji} {p.name}: {r.title}', at, at + timedelta(minutes=15),
                      all_day=False, desc=r.description or '', alarm_days=0)
            else:
                event(f'rem-{r.id}', f'{r.get_emoji} {p.name}: {r.title}', r.reminder_date, desc=r.description or '')
        if p.birthdate:
            if p.birthdate.month == 2 and p.birthdate.day == 29:
                # leap-day birthdays: last day of February every year (28th, or 29th in leap years)
                event(f'bday-{p.id}', f'🎂 {p.name}\'s birthday', date(p.birthdate.year, 2, 29),
                      rrule='FREQ=YEARLY;BYMONTH=2;BYMONTHDAY=-1')
            else:
                event(f'bday-{p.id}', f'🎂 {p.name}\'s birthday', p.birthdate, rrule='FREQ=YEARLY')
    lines.append('END:VCALENDAR')
    return '\r\n'.join(_fold(l) for l in lines) + '\r\n'
