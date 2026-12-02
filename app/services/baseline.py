"""Each pet's own normal, learned from its daily check-ins and weigh-ins.

Owners rate appetite and energy differently, and a senior cat's normal is not a puppy's. So instead
of one model for every pet, PawPal compares the last week with the same pet's earlier weeks:

- Learning period: 7 to 63 days ago; this week is today and the 6 days before. The most recent week is never part of "normal", so an
  illness that is happening now can't hide by becoming the baseline.
- Nothing is said until the pet has MIN_DAYS answered check-ins in that period (cold start).
- A missing check-in counts as "unknown", never as "fine".
- A signal needs MIN_HITS unusual days in the last week, AND a count so high that it would happen
  by chance less than 1 time in 20 at the pet's own usual rate (binomial tail). One odd day, or a
  pet that often has quiet days, does not raise an alarm.
- Signals say "unusual for Luna", with the numbers behind them. They are never shown as a
  percentage or a risk score, and "nothing unusual" is never worded as "healthy".
- Emergency rules (insights.checkin_alerts, the Safety Center) run separately and are never
  silenced by this module.
- Nothing is trained across users: each pet's normal uses only that pet's own records.

`analyse()` is a pure function over plain data, so it can be tested and replayed over history
(see `flask signals-report`). `for_pet()` loads the data and applies owners' recorded outcomes.
"""
from datetime import timedelta
from math import comb
from statistics import median

from app.services.care_engine import _t
from app.timeutil import local_today

RECENT_DAYS = 7
LEARN_FROM_DAYS = 63
LEARN_TO_DAYS = RECENT_DAYS   # learning ends where 'this week' (today and the 6 days before) begins
MIN_DAYS = 14          # answered check-ins needed in the learning period
MIN_RECENT = 3         # answered days needed in the last week to judge it
MIN_HITS = 2           # unusual days needed in the last week
ALPHA = 0.05           # "would happen by chance less than 1 time in 20"

WEIGHT_MIN_PRIOR = 3   # earlier weigh-ins needed for a usual weight
WEIGHT_RECENT_DAYS = 30
WEIGHT_GAP_DAYS = 21   # weigh-ins this close to the latest one don't count as "usual"
WEIGHT_WINDOW_DAYS = 180
WEIGHT_MIN_CHANGE = 0.05

# Outcomes that close an episode: the signal moves to "handled" instead of showing as an alert.
CLOSING = ('vet_clear', 'resolved', 'mistap')

LEVEL_WORD = {
    'appetite': {1: 'Picky / low', 2: 'Normal', 3: 'Extra hungry'},
    'energy': {1: 'Low', 2: 'Normal', 3: 'Bouncy'},
}


def outcome_labels():
    return {
        'vet_problem': _t('Vet found a problem'),
        'vet_clear': _t('Vet said nothing serious'),
        'resolved': _t('Got better on its own'),
        'mistap': _t('Not real: I tapped wrong'),
        'watching': _t('Still watching'),
    }


def binomial_tail(k, n, p):
    """Chance of k or more unusual days out of n when each day is unusual with chance p."""
    if k <= 0:
        return 1.0
    return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def _smoothed_rate(hits, n):
    """Usual rate with a small prior, so '0 of 30' means 'rare', not 'impossible'."""
    return (hits + 0.5) / (n + 1)


def _every(hits, n):
    return max(1, round(n / hits)) if hits else None


def _is_noisy(rows):
    from app.services.insights import is_noisy
    return is_noisy(rows)


# ---------------------------------------------------------------------------------------------
# The pure part
# ---------------------------------------------------------------------------------------------

def _count_signal(key, name, learn, recent, unusual, icon, title, usual_text):
    """Compare how often `unusual(row)` happened recently with the pet's own usual rate.
    `learn`/`recent` hold only rows where the field was answered."""
    n, m = len(learn), len(recent)
    if n < MIN_DAYS:
        return None, None
    base_hits = sum(1 for r in learn if unusual(r))
    hits = [r for r in recent if unusual(r)]
    p = _smoothed_rate(base_hits, n)
    normal = {'key': key, 'hits': base_hits, 'n': n, 'every': _every(base_hits, n)}
    if m < MIN_RECENT or len(hits) < MIN_HITS or binomial_tail(len(hits), m, p) >= ALPHA:
        return normal, None
    if base_hits:
        why = _t('Normally about 1 day in %(every)s; this week %(k)s of %(m)s days.',
                 every=_every(base_hits, n), k=len(hits), m=m)
    else:
        why = _t('Not once in the %(n)s days PawPal learned from; this week %(k)s of %(m)s days.',
                 n=n, k=len(hits), m=m)
    return normal, {
        'source': 'normal', 'key': key, 'icon': icon, 'title': title, 'why': why,
        'usual': usual_text,
        'detail': _t("Compared with %(name)s's own normal, not with other pets. If it continues or comes with "
                     "other changes, call your vet.", name=name),
        'since': min(r.checkin_date for r in hits),
    }


def _weight(name, weights, today):
    """weights: [(date, kg)] oldest first. Returns (normal, signal)."""
    if not weights:
        return None, None
    last_day, last_kg = weights[-1]
    prior = [kg for d, kg in weights
             if last_day - timedelta(days=WEIGHT_WINDOW_DAYS) <= d <= last_day - timedelta(days=WEIGHT_GAP_DAYS)]
    if len(prior) < WEIGHT_MIN_PRIOR:
        return None, None
    usual = median(prior)
    if not usual:
        return None, None
    # How much this pet's weight normally wobbles (median absolute deviation, scaled like a SD).
    spread = 1.4826 * median(abs(kg - usual) for kg in prior)
    normal = {'key': 'weight', 'usual': round(usual, 2), 'spread': round(spread, 2)}
    if (today - last_day).days > WEIGHT_RECENT_DAYS:
        return normal, None
    change = (last_kg - usual) / usual
    threshold = max(WEIGHT_MIN_CHANGE, 3 * spread / usual)
    if abs(change) < threshold:
        return normal, None
    pct = f'{change * 100:+.1f}%'
    title = (_t('%(name)s weighs less than usual', name=name) if change < 0
             else _t('%(name)s weighs more than usual', name=name))
    return normal, {
        'source': 'normal', 'key': 'weight', 'icon': '⚖️', 'title': title,
        'why': (_t('Usually about %(usual)s kg (normally within ±%(spread)s kg); %(latest)s kg on %(date)s, %(pct)s.',
                   usual=f'{usual:g}', spread=f'{spread:.2f}', latest=f'{last_kg:g}',
                   date=last_day.strftime('%d %b'), pct=pct) if spread >= 0.05 else
                _t('Usually about %(usual)s kg; %(latest)s kg on %(date)s, %(pct)s.',
                   usual=f'{usual:g}', latest=f'{last_kg:g}', date=last_day.strftime('%d %b'), pct=pct)),
        'usual': _t('about %(kg)s kg', kg=f'{usual:g}'),
        'detail': _t('A steady change of 5 per cent or more is worth mentioning to your vet, especially in older pets.'),
        'since': last_day,
    }


def analyse(name, checkins, weights, today):
    """Pure analysis. checkins: objects with checkin_date, appetite, energy, stool, vomited
    (any order, any dates); weights: [(date, kg)] oldest first."""
    learn_start = today - timedelta(days=LEARN_FROM_DAYS)
    learn_end = today - timedelta(days=LEARN_TO_DAYS)
    recent_start = today - timedelta(days=RECENT_DAYS - 1)
    learn = [c for c in checkins if learn_start <= c.checkin_date <= learn_end]
    recent = [c for c in checkins if recent_start <= c.checkin_date <= today]
    answered = len({c.checkin_date for c in learn
                    if c.appetite is not None or c.energy is not None or c.stool is not None})
    recent_answered = len({c.checkin_date for c in recent
                           if c.appetite is not None or c.energy is not None or c.stool is not None})
    noisy = _is_noisy(recent)
    normal, signals = {}, []

    for field, icon, title in (
            ('appetite', '🍽️', _t('%(name)s is eating less than usual', name=name)),
            ('energy', '😴', _t('%(name)s has less energy than usual', name=name))):
        lv = [c for c in learn if getattr(c, field) is not None]
        rv = [c for c in recent if getattr(c, field) is not None]
        if len(lv) < MIN_DAYS:
            continue
        typical = int(median(getattr(c, field) for c in lv))
        share = round(100 * sum(1 for c in lv if getattr(c, field) == typical) / len(lv))
        word = _t(LEVEL_WORD[field][typical])
        usual_text = _t('usually %(word)s (on %(share)s of every 100 days)', word=word, share=share)
        normal[field] = {'key': field, 'typical': typical, 'word': word, 'share': share}
        if typical == 1 or noisy:
            continue   # can't go below "low"; noisy answers are not read as patterns
        _, sig = _count_signal(field, name, lv, rv, lambda c, f=field, t=typical: getattr(c, f) < t,
                               icon, title, usual_text)
        if sig:
            signals.append(sig)

    lv = [c for c in learn if c.stool is not None]
    rv = [c for c in recent if c.stool is not None]
    norm, sig = _count_signal('stool', name, lv, rv, lambda c: c.stool != 'normal', '💩',
                              _t("%(name)s's poop is off more often than usual", name=name),
                              _t('off about 1 day in %(every)s', every=_every(sum(1 for c in lv if c.stool != 'normal'), len(lv)) or '—'))
    if norm:
        normal['stool'] = norm
    if sig:
        signals.append(sig)

    lv = [c for c in learn if c.appetite is not None or c.energy is not None or c.stool is not None or c.vomited]
    rv = [c for c in recent if c.appetite is not None or c.energy is not None or c.stool is not None or c.vomited]
    norm, sig = _count_signal('vomit', name, lv, rv, lambda c: bool(c.vomited), '🤢',
                              _t('%(name)s is vomiting more often than usual', name=name),
                              _t('about 1 day in %(every)s', every=_every(sum(1 for c in lv if c.vomited), len(lv)) or '—'))
    if norm:
        normal['vomit'] = norm
    if sig:
        signals.append(sig)

    wnorm, wsig = _weight(name, weights, today)
    if wnorm:
        normal['weight'] = wnorm
    if wsig:
        signals.append(wsig)

    return {
        'ready': answered >= MIN_DAYS, 'answered': answered, 'need': MIN_DAYS,
        'recent_answered': recent_answered, 'recent_need': MIN_RECENT,
        'learn_from': learn_start, 'learn_to': learn_end, 'noisy': noisy,
        'normal': normal, 'signals': signals,
    }


# ---------------------------------------------------------------------------------------------
# Loading data and applying owners' outcomes
# ---------------------------------------------------------------------------------------------

def _load(pet, today):
    from app.models.care import HealthCheckin, WeightLog
    rows = HealthCheckin.query.filter(
        HealthCheckin.pet_id == pet.id,
        HealthCheckin.checkin_date >= today - timedelta(days=LEARN_FROM_DAYS),
        HealthCheckin.checkin_date <= today).all()
    weights = [(w.logged_on, w.weight_kg) for w in WeightLog.query.filter(
        WeightLog.pet_id == pet.id, WeightLog.logged_on <= today).order_by(WeightLog.logged_on).all()]
    return rows, weights


def outcomes_for(pet):
    from app.models.care import AlertOutcome
    return {(o.source, o.signal, o.since): o for o in AlertOutcome.query.filter_by(pet_id=pet.id).all()}


def for_pet(pet, today=None):
    """analyse() for one pet, with each signal's recorded outcome attached. Signals whose
    episode the owner closed (vet said fine, got better, mis-tap) move to `handled`."""
    today = today or local_today()
    rows, weights = _load(pet, today)
    out = analyse(pet.name, rows, weights, today)
    outcomes = outcomes_for(pet)
    labels = outcome_labels()
    active, handled = [], []
    for s in out['signals']:
        o = outcomes.get((s['source'], s['key'], s['since']))
        s['outcome'] = o.outcome if o else None
        s['outcome_label'] = labels.get(o.outcome) if o else None
        s['note'] = o.note if o else None
        (handled if o and o.outcome in CLOSING else active).append(s)
    for s in active:
        s['changes'] = recent_changes(pet, s['since'], today)
    out['signals'], out['handled'] = active, handled
    return out


CHANGE_LOOKBACK_DAYS = 14


def recent_changes(pet, since, today=None):
    """Things that changed in the 2 weeks before a signal started (and since): new or stopped
    medicines, a new meal plan, vaccines, vet records and visits. Shown next to the signal so the
    owner and vet can judge it. PawPal states the facts and doesn't guess the cause."""
    from app.models.medication import Medication, FeedingSchedule
    from app.models.vaccination import Vaccination
    from app.models.health import HealthRecord
    from app.models.appointment import Appointment
    from app.timeutil import utc_to_local_date
    today = today or local_today()
    start = since - timedelta(days=CHANGE_LOOKBACK_DAYS)

    def within(d):
        return d is not None and start <= d <= today

    out = []
    for m in Medication.query.filter_by(pet_id=pet.id).all():
        if within(m.start_date):
            out.append((m.start_date, '💊', _t('Started %(name)s', name=m.name)))
        ended = m.stopped_on or (m.end_date if m.end_date and m.end_date < today else None)
        if within(ended):
            out.append((ended, '💊', _t('Stopped %(name)s', name=m.name)))
    for f in FeedingSchedule.query.filter_by(pet_id=pet.id).all():
        d = utc_to_local_date(f.created_at) if f.created_at else None
        if within(d):
            out.append((d, '🍽️', _t('New meal plan: %(food)s', food=f.food_name)))
    for v in Vaccination.query.filter_by(pet_id=pet.id).all():
        if within(v.administered_date):
            out.append((v.administered_date, '💉', _t('%(name)s vaccine', name=v.vaccine_name)))
    for h in HealthRecord.query.filter_by(pet_id=pet.id).all():
        d = h.date.date() if h.date else None
        if within(d) and (h.record_type or '').lower() != 'vaccination':
            out.append((d, '🩺', _t('%(kind)s recorded', kind=_t(h.record_type) if h.record_type else _t('Vet record'))))
    for a in Appointment.query.filter_by(pet_id=pet.id).all():
        d = a.date.date() if a.date else None
        if within(d) and d <= today and a.status != 'cancelled':
            out.append((d, '🏥', _t('Vet visit: %(title)s', title=a.title)))
    out.sort(key=lambda x: x[0], reverse=True)
    return [{'date': d, 'icon': icon, 'text': text} for d, icon, text in out[:5]]


def alerts_for_today(pet, today=None):
    """Rule alerts first (never silenced), then this pet's unusual-for-them signals, in the
    same shape the Today page already renders."""
    from app.services import insights as ins
    today = today or local_today()
    alerts = ins.checkin_alerts(pet, today)
    base = for_pet(pet, today)
    covered = {a.get('key') for a in alerts}
    for s in base['signals']:
        if s['key'] in covered:
            continue      # a general rule already says it more strongly
        alerts.append({'level': 'watch', 'icon': s['icon'], 'title': s['title'],
                       'detail': s['why'], 'key': s['key']})
    return alerts


def history(pet, limit=8):
    from app.models.care import AlertOutcome
    labels = outcome_labels()
    rows = AlertOutcome.query.filter_by(pet_id=pet.id).order_by(AlertOutcome.since.desc()).limit(limit).all()
    return [{'since': o.since, 'signal': o.signal, 'source': o.source, 'outcome': o.outcome,
             'label': labels.get(o.outcome, o.outcome), 'note': o.note} for o in rows]


SIGNAL_NAMES = {
    'appetite': 'Appetite', 'energy': 'Energy', 'stool': 'Poop', 'vomit': 'Vomiting',
    'weight': 'Weight', 'herbivore': 'Not eating / no droppings',
}


# ---------------------------------------------------------------------------------------------
# Evaluation: how often alerts fire, and what owners said happened (`flask signals-report`)
# ---------------------------------------------------------------------------------------------

MIN_ANSWERS_TO_JUDGE = 30


def replay(pet, days=90, today=None):
    """Re-run both kinds of alerts for each of the last `days` days, using only data that existed
    on that day. Returns the distinct episodes {(source, key, since)} and the days covered."""
    from app.models.care import HealthCheckin, WeightLog
    from app.services import insights as ins
    today = today or local_today()
    start = today - timedelta(days=days - 1)
    rows = HealthCheckin.query.filter(
        HealthCheckin.pet_id == pet.id,
        HealthCheckin.checkin_date >= start - timedelta(days=LEARN_FROM_DAYS)).all()
    weights = [(w.logged_on, w.weight_kg) for w in
               WeightLog.query.filter_by(pet_id=pet.id).order_by(WeightLog.logged_on).all()]
    first = min((r.checkin_date for r in rows), default=None)
    episodes = set()
    covered = 0
    for i in range(days):
        day = start + timedelta(days=i)
        if first is None or day < first:
            continue
        covered += 1
        upto = [r for r in rows if r.checkin_date <= day]
        out = analyse(pet.name, upto, [w for w in weights if w[0] <= day], day)
        episodes |= {('normal', s['key'], s['since']) for s in out['signals']}
        episodes |= {('rule', a['key'], a['since']) for a in ins.checkin_alerts(pet, day) if a.get('key') and a.get('since')}
    return episodes, covered


def report(days=90, today=None):
    from app.models.care import AlertOutcome
    from app.models.pet import Pet
    today = today or local_today()
    pets = Pet.query.all()
    lines = [f'PawPal signals report, {today:%d %b %Y} (last {days} days)', '']

    ready = sum(1 for p in pets if for_pet(p, today)['ready'])
    lines.append(f'Pets: {len(pets)} ({ready} with a learned normal, {len(pets) - ready} still learning)')

    # 1. Alert burden: how many separate alert episodes a pet gets per month.
    burden = {'normal': 0, 'rule': 0}
    answered = {'normal': 0, 'rule': 0}
    pet_days = 0
    outcomes = {(o.pet_id, o.source, o.signal, o.since) for o in AlertOutcome.query.all()}
    for p in pets:
        eps, covered = replay(p, days, today)
        pet_days += covered
        for src, key, since in eps:
            burden[src] += 1
            answered[src] += (p.id, src, key, since) in outcomes
    lines.append('')
    lines.append('Alert episodes (replayed day by day with only the data known on that day):')
    if pet_days:
        months = pet_days / 30
        for src, label in (('rule', 'general rules'), ('normal', "pet's own normal")):
            n = burden[src]
            rate = f'{n / months:.1f}' if months else '-'
            share = f'{100 * answered[src] / n:.0f}%' if n else '-'
            lines.append(f'  {label:<18} {n:>4} episodes, {rate} per pet per month, owners answered {share}')
        lines.append('  (More than about 2 per pet per month risks alert fatigue.)')
    else:
        lines.append('  No check-ins yet.')

    # 2. Ground truth: what owners said happened.
    rows = AlertOutcome.query.all()
    lines.append('')
    lines.append(f'What happened after alerts ({len(rows)} answers):')
    if rows:
        table = {}
        for o in rows:
            t = table.setdefault((o.source, o.signal), dict.fromkeys(('vet_problem', 'vet_clear', 'resolved', 'mistap', 'watching'), 0))
            t[o.outcome] = t.get(o.outcome, 0) + 1
        lines.append(f'  {"source":<7} {"signal":<10} {"vet: problem":>12} {"vet: clear":>10} {"got better":>10} {"mis-tap":>8} {"watching":>9}  confirmed by vet')
        for (src, sig), t in sorted(table.items()):
            seen = t['vet_problem'] + t['vet_clear']
            conf = f"{100 * t['vet_problem'] / seen:.0f}% of {seen}" if seen else '-'
            lines.append(f"  {src:<7} {sig:<10} {t['vet_problem']:>12} {t['vet_clear']:>10} {t['resolved']:>10} {t['mistap']:>8} {t['watching']:>9}  {conf}")
        by_species = {}
        for o in rows:
            by_species.setdefault(o.species or '?', []).append(o.outcome)
        lines.append('  By species: ' + ', '.join(
            f"{sp} {sum(x == 'vet_problem' for x in v)}/{len(v)} vet-confirmed" for sp, v in sorted(by_species.items())))
    if len(rows) < MIN_ANSWERS_TO_JUDGE:
        lines.append(f'  Fewer than {MIN_ANSWERS_TO_JUDGE} answers: too few to judge how accurate the alerts are yet.')
    lines.append('')
    lines.append('Owner answers are not diagnoses. Before changing thresholds, review a sample with a vet.')
    return lines
