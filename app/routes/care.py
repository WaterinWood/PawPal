"""Today dashboard, Care Hub, Pet Passport, Sitter link, Lost mode and Safety Center."""
import io
import json
import math
import os
import re
from datetime import date, datetime, timedelta

import segno
from flask import (Blueprint, render_template, request, redirect, url_for, flash, jsonify,
                   abort, Response)
from flask_login import login_required, current_user, login_user
from flask_babel import gettext as _t

from app import db
from app.security import safe_back, safe_next
from app.models.pet import Pet
from app.models.care import CareLog, WeightLog, HealthCheckin, VetQuestion, AssistantMessage, AlertOutcome
from app.models.user import User
from app.models.medication import Medication, FeedingSchedule
from app.models.vaccination import Vaccination
from app.models.allergy import Allergy
from app.models.reminder import Reminder
from app.models.appointment import Appointment
from app.services import care_engine as ce
from app.services import safety_data as sd
from app.services import insights as ins
from app.services import baseline as bl
from app.timeutil import local_today, local_now  # noqa: F401

care_bp = Blueprint('care', __name__)


# ---------------------------------------------------------------- helpers

def _own_pet_or_404(pet_id):
    pet = Pet.query.get_or_404(pet_id)
    if pet.owner_id != current_user.id:
        abort(404)
    return pet


def _public_url(endpoint, **kw):
    """Absolute URL for links people share (QR codes, sitter links). Set PUBLIC_BASE_URL
    (e.g. https://pawpal.example.com) when the app runs behind a domain."""
    base = os.environ.get('PUBLIC_BASE_URL')
    if base:
        return base.rstrip('/') + url_for(endpoint, **kw)
    return url_for(endpoint, _external=True, **kw)


def _script_json(data):
    """JSON for embedding in a <script> tag: UTF-8 text, with '</' escaped so it can't end the tag."""
    return json.dumps(data, ensure_ascii=False).replace('</', '<\\/')


def _ai_ready():
    from app.services import assistant as ai
    if getattr(current_user, 'is_demo', False) and not ai.demo_ai_allowed():
        return False
    return ai.is_configured()


def _parse_date(value, default=None):
    if not value:
        return default
    try:
        return datetime.strptime(value, '%Y-%m-%d').date()
    except ValueError:
        return default


def _float(value, lo=None, hi=None):
    """Parse a finite number; None if missing, not a number, inf/nan or outside [lo, hi]."""
    try:
        v = float(value) if value not in (None, '') else None
    except (TypeError, ValueError):
        return None
    if v is None or not math.isfinite(v):
        return None
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        return None
    return v


def _int(value, lo=None, hi=None):
    v = _float(value, lo, hi)
    return int(v) if v is not None and v == int(v) else None


def _toggle_task(pet, key, who, desired=None):
    """Set (or flip, if `desired` is None) a task's done-state for today. Returns the new state.
    Passing the desired state makes repeated/stale clicks harmless (idempotent)."""
    from sqlalchemy.exc import IntegrityError
    today = local_today()
    log = CareLog.query.filter_by(pet_id=pet.id, task_key=key, log_date=today).first()
    reminder = None
    if key.startswith('rem-'):
        try:
            reminder = db.session.get(Reminder, int(key.split('-', 1)[1]))
        except ValueError:
            reminder = None
        if not reminder or reminder.pet_id != pet.id:
            abort(400)
    want = (log is None) if desired is None else bool(desired)
    if not want and log:
        db.session.delete(log)
    elif want and not log:
        db.session.add(CareLog(pet_id=pet.id, task_key=key, log_date=today, done_by=who))
    if reminder:
        reminder.is_completed = want
        reminder.is_read = reminder.is_read or want
    try:
        db.session.commit()
    except IntegrityError:          # someone else ticked it at the same moment — it is done either way
        db.session.rollback()
    return want


def _desired(data):
    v = data.get('done') if hasattr(data, 'get') else None
    if v is None:
        return None
    return str(v).lower() in ('1', 'true', 'yes', 'on')


@care_bp.app_template_filter('longdate')
def longdate_filter(d):
    from flask_babel import format_date
    from app import get_locale
    return format_date(d, 'y年M月d日 EEEE' if get_locale() == 'zh' else 'EEEE, d MMMM')


@care_bp.app_template_filter('relday')
def relday_filter(d):
    label = ce.relative_day(d)
    if label.endswith(' days ago'):
        return _t('%(n)s days ago', n=label.split()[0])
    return _t(label)


@care_bp.app_context_processor
def inject_helpers():
    return {'sd_levels': sd.LEVELS}


# ---------------------------------------------------------------- Today

@care_bp.route('/today')
@login_required
def today():
    pets = Pet.query.filter_by(owner_id=current_user.id).order_by(Pet.id).all()
    if not pets:
        return render_template('care/welcome.html')
    day = local_today()
    done = ce.done_map([p.id for p in pets], day)
    cards = []
    total = finished = 0
    for p in pets:
        plan = ce.tasks_for_today(p, current_user.id, done, day)
        well = ce.wellness(p, day)
        cards.append({'pet': p, 'plan': plan, 'well': well, 'human_age': ce.human_age(p),
                      'stage': ce.life_stage(p), 'checkin': ins.checkin_today(p, day),
                      'alerts': bl.alerts_for_today(p, day)})
        total += plan['total']
        finished += plan['done']
    lost = [p for p in pets if p.lost_mode]
    streak_now = ce.streak(pets, day)
    todays_appts = Appointment.query.filter(
        Appointment.pet_id.in_([p.id for p in pets]), Appointment.status == 'scheduled',
        Appointment.date >= datetime.combine(day, datetime.min.time()),
        Appointment.date <= datetime.combine(day, datetime.max.time())).all()
    return render_template('care/today.html', cards=cards, total=total, finished=finished,
                           pct=int(round(100 * finished / total)) if total else 100,
                           streak=streak_now, upcoming=ce.upcoming(pets, current_user.id),
                           lost=lost, todays_appts=todays_appts, greeting=ce.greeting(), day=day,
                           badges=ins.achievements(current_user, pets, streak=streak_now),
                           APPETITE=ins.APPETITE, ENERGY=ins.ENERGY, STOOL=ins.STOOL)


@care_bp.route('/today/state')
@login_required
def today_state():
    """Current done-state for every pet, polled by the Today page so ticks made by a sitter or
    another household member show up without a reload."""
    pets = Pet.query.filter_by(owner_id=current_user.id).all()
    day = local_today()
    done = ce.done_map([p.id for p in pets], day)
    out = {}
    for p in pets:
        plan = ce.tasks_for_today(p, current_user.id, done, day)
        out[str(p.id)] = {'done_keys': [t['key'] for g in plan['groups'] for t in g['tasks'] if t['done']],
                          'by': {t['key']: t['done_by'] for g in plan['groups'] for t in g['tasks'] if t['done']},
                          'done': plan['done'], 'total': plan['total'], 'pct': plan['pct']}
    return jsonify({'pets': out})


@care_bp.route('/today/toggle', methods=['POST'])
@login_required
def toggle():
    data = request.get_json(silent=True) or request.form
    pet_id = _int(data.get('pet_id'), 1)
    if pet_id is None:
        abort(400)
    pet = _own_pet_or_404(pet_id)
    key = (data.get('key') or '')[:60]
    valid = {t['key'] for g in ce.tasks_for_today(pet, current_user.id)['groups'] for t in g['tasks']}
    valid |= {l.task_key for l in CareLog.query.filter_by(pet_id=pet.id, log_date=local_today()).all()}
    if key not in valid:
        abort(400)
    state = _toggle_task(pet, key, current_user.username, _desired(data))
    plan = ce.tasks_for_today(pet, current_user.id)
    pets = Pet.query.filter_by(owner_id=current_user.id).all()
    return jsonify({'done': state, 'pet_done': plan['done'], 'pet_total': plan['total'],
                    'pet_pct': plan['pct'], 'streak': ce.streak(pets)})


# ---------------------------------------------------------------- Care Hub

@care_bp.route('/care/pet/<int:pet_id>')
@login_required
def hub(pet_id):
    pet = _own_pet_or_404(pet_id)
    pet.ensure_token()
    pet.ensure_sitter_token()
    db.session.commit()
    tab = request.args.get('tab', 'overview')
    stage = ce.life_stage(pet)
    vaccs = Vaccination.query.filter_by(pet_id=pet.id).order_by(Vaccination.administered_date.desc()).all()
    return render_template(
        'care/hub.html', pet=pet, tab=tab,
        well=ce.wellness(pet), human_age=ce.human_age(pet), stage=stage,
        stage_tips=ce.STAGE_TIPS.get(stage, []),
        plan=ce.tasks_for_today(pet, current_user.id),
        feedings=FeedingSchedule.query.filter_by(pet_id=pet.id).all(),
        meds=Medication.query.filter_by(pet_id=pet.id).order_by(Medication.is_active.desc(), Medication.start_date.desc()).all(),
        vaccs=vaccs, allergies=ce.allergies_for(pet),
        weights=list(reversed(WeightLog.query.filter_by(pet_id=pet.id).order_by(WeightLog.logged_on).all())),
        chart=ce.weight_chart(pet), trend=ce.weight_trend(pet),
        passport_url=_public_url('care.passport', token=pet.share_token),
        sitter_url=_public_url('care.sitter', token=pet.sitter_token),
        today=local_today(),
        grid=ins.checkin_grid(pet, 28), checkin=ins.checkin_today(pet), alerts=ins.checkin_alerts(pet),
        base=bl.for_pet(pet), outcome_history=bl.history(pet), OUTCOMES=bl.outcome_labels(),
        SIGNAL_NAMES=bl.SIGNAL_NAMES, rule_outcomes=bl.outcomes_for(pet),
        checkin_streak=ins.checkin_streak(pet), tone=ins.cell_tone,
        APPETITE=ins.APPETITE, ENERGY=ins.ENERGY, STOOL=ins.STOOL,
        questions=VetQuestion.query.filter_by(pet_id=pet.id).order_by(VetQuestion.is_done, VetQuestion.created_at.desc()).all(),
        refill=ins.refill_status, nutrition=ins.nutrition(pet), BCS=ins.BCS_LABELS,
        ai_ready=_ai_ready(),
    )


@care_bp.route('/care/pet/<int:pet_id>/feeding', methods=['POST'])
@login_required
def add_feeding(pet_id):
    pet = _own_pet_or_404(pet_id)
    f = request.form
    if not f.get('food_name') or not f.get('amount'):
        flash(_t('Food and amount are required.'), 'error')
    else:
        times = [t for t in (f.get('time_1'), f.get('time_2'), f.get('time_3')) if t]
        db.session.add(FeedingSchedule(
            pet_id=pet.id, food_name=f['food_name'].strip(), food_type=f.get('food_type'),
            amount=f['amount'].strip(), frequency={1: 'Once daily', 2: 'Twice daily', 3: 'Three times daily'}.get(len(times), 'Daily'),
            time_1=times[0] if len(times) > 0 else None, time_2=times[1] if len(times) > 1 else None,
            time_3=times[2] if len(times) > 2 else None, dietary_restrictions=f.get('dietary_restrictions') or None))
        db.session.commit()
        flash(_t('Meal plan added for %(name)s — it now appears on your Today list.', name=pet.name), 'success')
    return redirect(url_for('care.hub', pet_id=pet.id, tab='routine'))


@care_bp.route('/care/pet/<int:pet_id>/medication', methods=['POST'])
@login_required
def add_medication(pet_id):
    pet = _own_pet_or_404(pet_id)
    f = request.form
    if not f.get('name') or not f.get('dosage'):
        flash(_t('Medicine name and dose are required.'), 'error')
    else:
        db.session.add(Medication(
            pet_id=pet.id, name=f['name'].strip(), dosage=f['dosage'].strip(),
            frequency=f.get('frequency') or 'Once daily',
            start_date=_parse_date(f.get('start_date'), local_today()), end_date=_parse_date(f.get('end_date')),
            reason=f.get('reason') or None, prescribed_by=f.get('prescribed_by') or None, is_active=True))
        db.session.commit()
        flash(_t('%(name)s added — doses will show up on Today.', name=f['name']), 'success')
    return redirect(url_for('care.hub', pet_id=pet.id, tab='routine'))


@care_bp.route('/care/pet/<int:pet_id>/medication/<int:med_id>/stop', methods=['POST'])
@login_required
def stop_medication(pet_id, med_id):
    pet = _own_pet_or_404(pet_id)
    med = Medication.query.filter_by(id=med_id, pet_id=pet.id).first_or_404()
    med.is_active = not med.is_active
    med.stopped_on = None if med.is_active else local_today()   # planned end_date is left untouched
    db.session.commit()
    return redirect(url_for('care.hub', pet_id=pet.id, tab='routine'))


@care_bp.route('/care/pet/<int:pet_id>/vaccination', methods=['POST'])
@login_required
def add_vaccination(pet_id):
    pet = _own_pet_or_404(pet_id)
    f = request.form
    given = _parse_date(f.get('administered_date'))
    if not f.get('vaccine_name') or not given:
        flash(_t('Vaccine name and date given are required.'), 'error')
    else:
        nxt = _parse_date(f.get('next_booster_date'))
        interval = _int(f.get('interval'), 1, 3650)
        if not nxt and interval:
            nxt = given + timedelta(days=interval)
        db.session.add(Vaccination(pet_id=pet.id, vaccine_name=f['vaccine_name'].strip(), vaccine_type=f.get('vaccine_type'),
                                   administered_date=given, next_booster_date=nxt,
                                   clinic_name=f.get('clinic_name') or None, veterinarian=f.get('veterinarian') or None))
        db.session.commit()
        flash(_t('%(name)s recorded.', name=f['vaccine_name']), 'success')
    return redirect(url_for('care.hub', pet_id=pet.id, tab='health'))


@care_bp.route('/care/pet/<int:pet_id>/allergy', methods=['POST'])
@login_required
def add_allergy(pet_id):
    pet = _own_pet_or_404(pet_id)
    f = request.form
    if not f.get('allergen_name'):
        flash(_t('What is the allergy to?'), 'error')
    else:
        db.session.add(Allergy(pet_id=pet.id, allergen_name=f['allergen_name'].strip(),
                               allergen_type=f.get('allergen_type') or 'Food', severity=f.get('severity') or 'Mild',
                               symptoms=f.get('symptoms') or None))
        db.session.commit()
        flash(_t('Allergy saved — it will be shown prominently on the passport.'), 'success')
    return redirect(url_for('care.hub', pet_id=pet.id, tab='health'))


@care_bp.route('/care/pet/<int:pet_id>/weight', methods=['POST'])
@login_required
def add_weight(pet_id):
    pet = _own_pet_or_404(pet_id)
    w = _float(request.form.get('weight_kg'), 0.01, 250)
    if not w:
        flash(_t('Enter a weight between 0.01 and 250 kg.'), 'error')
    else:
        day = _parse_date(request.form.get('logged_on'), local_today())
        if pet.weight and not WeightLog.query.filter_by(pet_id=pet.id).first():
            # keep the profile weight as the first data point, so deleting this weigh-in restores it
            from app.timeutil import utc_to_local_date
            start = utc_to_local_date(pet.created_at) if pet.created_at else day - timedelta(days=1)
            db.session.add(WeightLog(pet_id=pet.id, weight_kg=pet.weight, logged_on=min(start, day - timedelta(days=1)),
                                     note='Profile weight'))
        db.session.add(WeightLog(pet_id=pet.id, weight_kg=w, logged_on=day, note=request.form.get('note') or None))
        latest = WeightLog.query.filter_by(pet_id=pet.id).order_by(WeightLog.logged_on.desc()).first()
        if not latest or day >= latest.logged_on:
            pet.weight = w
        db.session.commit()
        flash(_t('Weigh-in saved: %(w)s kg.', w=f'{w:g}'), 'success')
    return redirect(url_for('care.hub', pet_id=pet.id, tab='weight'))


DELETABLE = {
    'feeding': (FeedingSchedule, 'routine'),
    'medication': (Medication, 'routine'),
    'vaccination': (Vaccination, 'health'),
    'allergy': (Allergy, 'health'),
    'weight': (WeightLog, 'weight'),
    'question': (VetQuestion, 'checkins'),
}


@care_bp.route('/care/pet/<int:pet_id>/<kind>/<int:item_id>/delete', methods=['POST'])
@login_required
def delete_item(pet_id, kind, item_id):
    pet = _own_pet_or_404(pet_id)
    if kind not in DELETABLE:
        abort(404)
    model, tab = DELETABLE[kind]
    item = model.query.filter_by(id=item_id, pet_id=pet.id).first_or_404()
    db.session.delete(item)
    if kind == 'weight':
        db.session.flush()
        latest = WeightLog.query.filter_by(pet_id=pet.id).order_by(WeightLog.logged_on.desc(), WeightLog.id.desc()).first()
        # current weight always follows the latest remaining weigh-in; with none left it is unknown,
        # never the value that was just deleted
        pet.weight = latest.weight_kg if latest else None
    db.session.commit()
    flash(_t('Removed.'), 'success')
    return redirect(url_for('care.hub', pet_id=pet.id, tab=tab))


@care_bp.route('/care/pet/<int:pet_id>/passport', methods=['POST'])
@login_required
def update_passport(pet_id):
    pet = _own_pet_or_404(pet_id)
    f = request.form
    for field in ('sex', 'size', 'color_markings', 'temperament', 'quirks', 'vet_name', 'vet_clinic',
                  'vet_phone', 'emergency_name', 'emergency_phone', 'microchip_id'):
        if field in f:
            setattr(pet, field, (f.get(field) or '').strip() or None)
    if 'neutered' in f:
        pet.neutered = {'yes': True, 'no': False}.get(f.get('neutered'))
    if f.get('privacy_form'):
        pet.public_microchip = bool(f.get('public_microchip'))
        pet.public_quirks = bool(f.get('public_quirks'))
        pet.public_med_reasons = bool(f.get('public_med_reasons'))
    if f.get('birthdate'):
        pet.birthdate = _parse_date(f.get('birthdate'), pet.birthdate)
    try:
        db.session.commit()
        flash(_t('Passport details saved.'), 'success')
    except Exception:
        db.session.rollback()
        flash(_t('That microchip number is already used by another pet.'), 'error')
    return redirect(url_for('care.hub', pet_id=pet.id, tab='passport'))


@care_bp.route('/care/pet/<int:pet_id>/lost', methods=['POST'])
@login_required
def lost_mode(pet_id):
    pet = _own_pet_or_404(pet_id)
    if request.form.get('action') == 'found':
        pet.lost_mode = False
        pet.lost_since = None
        flash(_t('So glad %(name)s is home! 🎉 The passport is back to normal.', name=pet.name), 'success')
    else:
        pet.lost_mode = True
        pet.lost_since = local_now()
        pet.lost_area = request.form.get('lost_area') or None
        pet.lost_note = request.form.get('lost_note') or None
        pet.ensure_token()
        flash(_t('Lost mode is on. Share the poster — anyone who scans the QR code can call you.'), 'warning')
    db.session.commit()
    return redirect(url_for('care.hub', pet_id=pet.id, tab='passport'))


@care_bp.route('/care/pet/<int:pet_id>/regenerate/<which>', methods=['POST'])
@login_required
def regenerate(pet_id, which):
    pet = _own_pet_or_404(pet_id)
    if which not in ('share', 'sitter'):
        abort(404)
    if which == 'sitter':
        pet.regenerate_sitter_token()
        flash(_t('New sitter link created. The old link no longer works.'), 'success')
    else:
        pet.regenerate_token()
        flash(_t('New passport link created. Old links and printed QR codes no longer work.'), 'success')
    db.session.commit()
    return redirect(url_for('care.hub', pet_id=pet.id, tab='passport'))


# ---------------------------------------------------------------- Public passport

def _pet_by_token(token, field='share_token'):
    pet = Pet.query.filter(getattr(Pet, field) == token).first()
    if not pet or not token:
        abort(404)
    return pet


@care_bp.route('/p/<token>')
def passport(token):
    pet = _pet_by_token(token)
    return render_template('care/passport.html', pet=pet, allergies=ce.allergies_for(pet),
                           meds=ce.current_meds(pet),
                           feedings=FeedingSchedule.query.filter_by(pet_id=pet.id).all(),
                           vaccs=Vaccination.query.filter_by(pet_id=pet.id).order_by(Vaccination.administered_date.desc()).all(),
                           human_age=ce.human_age(pet), poster=request.args.get('poster') == '1',
                           passport_url=_public_url('care.passport', token=pet.share_token),
                           card_url=_public_url('share.passport_card', token=pet.share_token),
                           today=local_today())


@care_bp.route('/p/<token>/qr.svg')
def passport_qr(token):
    pet = _pet_by_token(token)
    url = _public_url('care.passport', token=pet.share_token)
    buf = io.BytesIO()
    segno.make(url, error='m').save(buf, kind='svg', scale=8, border=2, dark='#1c2530', xmldecl=False)
    resp = Response(buf.getvalue(), mimetype='image/svg+xml')
    resp.headers['Cache-Control'] = 'no-store'
    return resp


# ---------------------------------------------------------------- Sitter link

@care_bp.route('/s/<token>')
def sitter(token):
    pet = _pet_by_token(token, 'sitter_token')
    plan = ce.tasks_for_today(pet, pet.owner_id, include_reminders=False)
    return render_template('care/sitter.html', pet=pet, plan=plan, allergies=ce.allergies_for(pet),
                           human_age=ce.human_age(pet), token=token, today=local_today())


@care_bp.route('/s/<token>/toggle', methods=['POST'])
def sitter_toggle(token):
    pet = _pet_by_token(token, 'sitter_token')
    data = request.get_json(silent=True) or request.form
    key = (data.get('key') or '')[:60]
    valid = {t['key'] for g in ce.tasks_for_today(pet, pet.owner_id, include_reminders=False)['groups']
             for t in g['tasks']}
    if key not in valid:
        abort(400)
    who = re.sub(r'\s+', ' ', str(data.get('who') or '')).strip()[:30]
    # Always labelled as a sitter so nobody can sign a tick as the owner.
    state = _toggle_task(pet, key, f'Sitter · {who}' if who else 'Sitter', _desired(data))
    plan = ce.tasks_for_today(pet, pet.owner_id, include_reminders=False)
    return jsonify({'done': state, 'pet_done': plan['done'], 'pet_total': plan['total'], 'pet_pct': plan['pct']})


# ---------------------------------------------------------------- Safety Center

@care_bp.route('/safety')
def safety():
    req_species = request.args.get('species', '').lower()
    species = 'cat' if req_species == 'cat' else 'dog'
    triage_species = {'dog': 'Dog', 'cat': 'Cat', 'rabbit': 'Rabbit', 'guinea pig': 'Guinea Pig'}.get(req_species)
    pets = []
    vet = None
    if current_user.is_authenticated:
        pets = Pet.query.filter_by(owner_id=current_user.id).all()
        vet = next((p for p in pets if p.vet_phone), None)
        if not request.args.get('species') and pets and pets[0].species == 'Cat':
            species = 'cat'
    levels = {k: dict(v, label=_t(v['label'])) for k, v in sd.LEVELS.items()}
    symptoms = [dict(x, label=_t(x['label']), group=_t(x['group'])) for x in sd.SYMPTOMS]
    advice = {k: dict(v, title=_t(v['title']), steps=[_t(st) for st in v['steps']]) for k, v in sd.TRIAGE_ADVICE.items()}
    i18n = {'because': _t('Because'), 'clinic': _t('Find nearest clinic'), 'nothing': _t('Nothing found for'),
            'unsure': _t("If your pet ate something you're unsure about, call your vet or a poison line."),
            'cats': {c: _t(c) for c in ('Food', 'Plant', 'Household', 'Medicine')},
            'why': {k: _t(k) for k in ('Several significant signs together', 'Very young pets dehydrate and decline quickly',
                                       'Seniors hide illness well', 'Several signs at once',
                                       'Small herbivores can develop GI stasis within hours')}}
    from app import get_locale
    items = sd.items_json()
    if get_locale() != 'en':
        # Show translated text, but keep the English name searchable too.
        items = [dict(i, name=_t(i['name']), why=_t(i['why']), todo=_t(i['todo']) if i['todo'] else '',
                      aliases=f"{i['aliases']}, {i['name']}") for i in items]
    return render_template('care/safety.html', items=_script_json(items), levels=levels,
                           symptoms=symptoms, advice=advice, poison_lines=sd.POISON_LINES,
                           species=species, triage_species=triage_species or ('Cat' if species == 'cat' else 'Dog'),
                           q=request.args.get('q', ''), pets=pets, vet=vet, i18n=i18n,
                           symptoms_json=_script_json(symptoms), advice_json=_script_json(advice))


# ---------------------------------------------------------------- Daily check-in

@care_bp.route('/care/pet/<int:pet_id>/checkin', methods=['POST'])
@login_required
def checkin(pet_id):
    pet = _own_pet_or_404(pet_id)
    data = request.get_json(silent=True) or request.form
    day = _parse_date(data.get('date'), local_today())
    if day > local_today():
        abort(400)
    c = HealthCheckin.query.filter_by(pet_id=pet.id, checkin_date=day).first()
    if str(data.get('clear', '')).lower() in ('1', 'true'):
        if c:
            db.session.delete(c)
            db.session.commit()
        if request.is_json:
            return jsonify({'ok': True, 'cleared': True, 'tone': 'empty', 'alerts': bl.alerts_for_today(pet),
                            'streak': ins.checkin_streak(pet)})
        flash(_t('Check-in cleared.'), 'success')
        return redirect(safe_back(url_for('care.hub', pet_id=pet.id, tab='checkins')))
    if not c:
        c = HealthCheckin(pet_id=pet.id, checkin_date=day, vomited=False)
        db.session.add(c)
    for field in ('appetite', 'energy'):
        if field in data and str(data.get(field)) in ('1', '2', '3'):
            setattr(c, field, int(data.get(field)))
    if 'stool' in data and data.get('stool') in ins.STOOL:
        c.stool = data.get('stool')
    if 'vomited' in data:
        raw = data.getlist('vomited')[-1] if hasattr(data, 'getlist') else data.get('vomited')
        c.vomited = str(raw).lower() in ('1', 'true', 'yes', 'on')
    if 'note' in data:
        c.note = (data.get('note') or '').strip()[:300] or None
    if data.get('stool') == '' and not request.is_json:
        c.stool = None
    for field in ('appetite', 'energy'):
        if field in data and data.get(field) == '' and not request.is_json:
            setattr(c, field, None)
    if c.appetite is None and c.energy is None and c.stool is None and not c.vomited and not c.note:
        # nothing was actually observed — don't store an empty day that would look "normal"
        if c.id:
            db.session.delete(c)
        else:
            db.session.expunge(c)
        db.session.commit()
        if request.is_json:
            return jsonify({'ok': True, 'cleared': True, 'tone': 'empty', 'alerts': bl.alerts_for_today(pet),
                            'streak': ins.checkin_streak(pet)})
        flash(_t('Nothing to save — tap at least one thing you saw.'), 'info')
        return redirect(safe_back(url_for('care.hub', pet_id=pet.id, tab='checkins')))
    db.session.commit()
    if request.is_json:
        return jsonify({'ok': True, 'tone': ins.cell_tone(c),
                        'alerts': bl.alerts_for_today(pet), 'streak': ins.checkin_streak(pet)})
    flash(_t('Check-in saved.'), 'success')
    return redirect(safe_back(url_for('care.hub', pet_id=pet.id, tab='checkins')))


# ---------------------------------------------------------------- Vet questions & report

@care_bp.route('/care/pet/<int:pet_id>/outcome', methods=['POST'])
@login_required
def record_outcome(pet_id):
    """The owner's answer to "What happened?" after an alert. This is PawPal's ground truth:
    it tells us which alerts were real (see `flask signals-report`)."""
    pet = _own_pet_or_404(pet_id)
    source = request.form.get('source')
    signal = request.form.get('signal', '')
    outcome = request.form.get('outcome')
    since = _parse_date(request.form.get('since'), None)
    if (source not in ('normal', 'rule') or signal not in bl.SIGNAL_NAMES
            or outcome not in AlertOutcome.OUTCOMES or since is None or since > local_today()):
        abort(400)
    note = (request.form.get('note') or '').strip()[:200] or None
    row = AlertOutcome.query.filter_by(pet_id=pet.id, source=source, signal=signal, since=since).first()
    if not row:
        row = AlertOutcome(pet_id=pet.id, source=source, signal=signal, since=since)
        db.session.add(row)
    row.outcome, row.note, row.species = outcome, note, pet.species
    db.session.commit()
    flash(_t('Thanks. This helps PawPal learn which alerts matter.'), 'success')
    return redirect(safe_back(url_for('care.hub', pet_id=pet.id, tab='checkins')))


@care_bp.route('/care/pet/<int:pet_id>/question', methods=['POST'])
@login_required
def add_question(pet_id):
    pet = _own_pet_or_404(pet_id)
    text = (request.form.get('text') or '').strip()
    if text:
        db.session.add(VetQuestion(pet_id=pet.id, text=text[:300]))
        db.session.commit()
    return redirect(safe_next(request.form.get('next'), url_for('care.hub', pet_id=pet.id, tab='checkins')))


@care_bp.route('/care/pet/<int:pet_id>/question/<int:qid>/toggle', methods=['POST'])
@login_required
def toggle_question(pet_id, qid):
    pet = _own_pet_or_404(pet_id)
    q = VetQuestion.query.filter_by(id=qid, pet_id=pet.id).first_or_404()
    q.is_done = not q.is_done
    if request.form.get('answer') is not None:
        q.answer = request.form.get('answer').strip()[:500] or None
    db.session.commit()
    return redirect(safe_next(request.form.get('next'), url_for('care.hub', pet_id=pet.id, tab='checkins')))


@care_bp.route('/care/pet/<int:pet_id>/vet-report')
@login_required
def vet_report(pet_id):
    pet = _own_pet_or_404(pet_id)
    today = local_today()
    since = today - timedelta(days=29)      # 30 days including today, same as the heatmap
    checkins = HealthCheckin.query.filter(HealthCheckin.pet_id == pet.id, HealthCheckin.checkin_date >= since) \
        .order_by(HealthCheckin.checkin_date).all()
    summary = {
        'days': len(checkins),
        'low_appetite': sum(1 for c in checkins if c.appetite == 1),
        'low_energy': sum(1 for c in checkins if c.energy == 1),
        'loose': sum(1 for c in checkins if c.stool in ('soft', 'diarrhoea')),
        'vomit': sum(1 for c in checkins if c.vomited),
    }
    notes = [c for c in checkins if c.note]
    from app.models.health import HealthRecord
    from app.models.activity import PetActivity
    acts = PetActivity.query.filter(PetActivity.pet_id == pet.id, PetActivity.activity_date >= since).all()
    return render_template(
        'care/vet_report.html', pet=pet, today=today, human_age=ce.human_age(pet), stage=ce.life_stage(pet),
        allergies=ce.allergies_for(pet), well=ce.wellness(pet),
        meds=ce.current_meds(pet, today),
        feedings=FeedingSchedule.query.filter_by(pet_id=pet.id).all(),
        vaccs=Vaccination.query.filter_by(pet_id=pet.id).order_by(Vaccination.administered_date.desc()).all(),
        weights=ce.weight_series(pet)[-8:], trend=ce.weight_trend(pet), chart=ce.weight_chart(pet, 520, 150, 24),
        grid=ins.checkin_grid(pet, 30), summary=summary, notes=notes, alerts=ins.checkin_alerts(pet),
        base=bl.for_pet(pet), outcome_history=bl.history(pet), SIGNAL_NAMES=bl.SIGNAL_NAMES,
        questions=VetQuestion.query.filter_by(pet_id=pet.id, is_done=False).order_by(VetQuestion.created_at).all(),
        records=HealthRecord.query.filter_by(pet_id=pet.id).order_by(HealthRecord.date.desc()).limit(5).all(),
        activity_minutes=sum(a.duration_minutes or 0 for a in acts), nutrition=ins.nutrition(pet),
        tone=ins.cell_tone, APPETITE=ins.APPETITE, ENERGY=ins.ENERGY, STOOL=ins.STOOL)


# ---------------------------------------------------------------- Refills & nutrition

@care_bp.route('/care/pet/<int:pet_id>/medication/<int:med_id>/supply', methods=['POST'])
@login_required
def med_supply(pet_id, med_id):
    pet = _own_pet_or_404(pet_id)
    med = Medication.query.filter_by(id=med_id, pet_id=pet.id).first_or_404()
    raw_add, raw_have = request.form.get('add'), request.form.get('have')
    add = _float(raw_add, 1, 10000)
    have = _float(raw_have, 0, 10000)
    if (raw_add not in (None, '') and add is None) or (raw_have not in (None, '') and have is None):
        flash(_t('Enter a number of doses between 0 and 10,000.'), 'error')       # keep tracking as it was
        return redirect(url_for('care.hub', pet_id=pet.id, tab='routine'))
    if add:
        st = ins.refill_status(med)
        med.supply_doses = (st['remaining'] if st else 0) + add
        flash(_t('Refill logged: %(n)s doses of %(name)s on hand.', n=f'{med.supply_doses:g}', name=med.name), 'success')
    elif have is not None:
        med.supply_doses = have
        flash(_t("Got it — %(n)s doses of %(name)s on hand. We'll warn you before it runs out.", n=f'{have:g}', name=med.name), 'success')
    else:
        med.supply_doses = None
        flash(_t('Stopped tracking supply for %(name)s.', name=med.name), 'success')
    med.supply_counted_on = local_today()
    db.session.commit()
    return redirect(url_for('care.hub', pet_id=pet.id, tab='routine'))


@care_bp.route('/care/pet/<int:pet_id>/nutrition', methods=['POST'])
@login_required
def update_nutrition(pet_id):
    pet = _own_pet_or_404(pet_id)
    f = request.form
    pet.activity_level = f.get('activity_level') or None
    bcs = f.get('body_condition')
    pet.body_condition = int(bcs) if bcs and bcs.isdigit() and 1 <= int(bcs) <= 9 else None
    pet.food_kcal = _float(f.get('food_kcal'), 1, 10000)
    pet.food_unit = f.get('food_unit') or None
    if f.get('neutered') in ('yes', 'no'):
        pet.neutered = f.get('neutered') == 'yes'
    db.session.commit()
    flash(_t('Nutrition plan updated.'), 'success')
    return redirect(url_for('care.hub', pet_id=pet.id, tab='nutrition'))


# ---------------------------------------------------------------- Achievements

@care_bp.route('/achievements')
@login_required
def achievements():
    pets = Pet.query.filter_by(owner_id=current_user.id).order_by(Pet.id).all()
    badges = ins.achievements(current_user, pets)
    return render_template('care/achievements.html', badges=badges, pets=pets, streak=ce.streak(pets),
                           earned=sum(1 for b in badges if b['earned']))


# ---------------------------------------------------------------- Calendar feed

def _calendar_url(user, webcal=False):
    url = _public_url('care.calendar_feed', token=user.calendar_token)
    return url.replace('https://', 'webcal://').replace('http://', 'webcal://') if webcal else url


@care_bp.route('/calendar')
@login_required
def calendar_settings():
    if not current_user.calendar_token:
        import secrets
        current_user.calendar_token = secrets.token_urlsafe(18)
        db.session.commit()
    pets = Pet.query.filter_by(owner_id=current_user.id).all()
    preview = ce.upcoming(pets, current_user.id, days=60) if pets else []
    return render_template('care/calendar.html', feed_url=_calendar_url(current_user),
                           webcal_url=_calendar_url(current_user, webcal=True), preview=preview)


@care_bp.route('/calendar/renew', methods=['POST'])
@login_required
def calendar_renew():
    import secrets
    current_user.calendar_token = secrets.token_urlsafe(18)
    db.session.commit()
    flash(_t('New calendar link created. Re-subscribe with the new link; the old one has stopped working.'), 'success')
    return redirect(url_for('care.calendar_settings'))


@care_bp.route('/calendar/<token>.ics')
def calendar_feed(token):
    user = User.query.filter_by(calendar_token=token).first() if token else None
    if not user:
        abort(404)
    pets = Pet.query.filter_by(owner_id=user.id).all()
    body = ins.ics_feed(user, pets, host=request.host.split(':')[0] or 'pawpal')
    resp = Response(body, mimetype='text/calendar')
    resp.headers['Content-Disposition'] = 'inline; filename="pawpal.ics"'
    resp.headers['Cache-Control'] = 'no-cache'
    return resp


# ---------------------------------------------------------------- Ask PawPal (AI)

@care_bp.route('/ask')
@login_required
def ask_page():
    from app.services import assistant as ai
    pets = Pet.query.filter_by(owner_id=current_user.id).order_by(Pet.id).all()
    if not pets:
        return redirect(url_for('care.today'))
    pet = next((p for p in pets if str(p.id) == request.args.get('pet')), pets[0])
    history = AssistantMessage.query.filter_by(user_id=current_user.id, pet_id=pet.id) \
        .order_by(AssistantMessage.created_at, AssistantMessage.id).all()
    demo_locked = bool(getattr(current_user, 'is_demo', False)) and not ai.demo_ai_allowed()
    return render_template('care/ask.html', pets=pets, pet=pet, history=history,
                           configured=ai.is_configured() and not demo_locked, demo_locked=demo_locked,
                           suggestions=ai.suggestions(pet), model=ai.MODEL)


@care_bp.route('/ask/<int:pet_id>', methods=['POST'])
@login_required
def ask_send(pet_id):
    from app.services import assistant as ai
    from app import get_locale
    pet = _own_pet_or_404(pet_id)
    question = ((request.get_json(silent=True) or {}).get('question') or '').strip()[:2000]
    if not question:
        return jsonify({'error': 'Type a question first.'}), 400
    if not ai.is_configured():
        return jsonify({'error': 'The assistant isn\'t set up yet — add ANTHROPIC_API_KEY to .env.'}), 503
    blocked = ai.reserve(current_user, 'chat')       # atomic: counts and reserves in one step
    if blocked:
        return jsonify({'error': blocked[1]}), blocked[0]
    history = [{'role': m.role, 'content': m.content} for m in AssistantMessage.query.filter_by(
        user_id=current_user.id, pet_id=pet.id).order_by(AssistantMessage.created_at, AssistantMessage.id).all()]
    try:
        reply = ai.ask(pet, history, question, language=get_locale())
    except ai.AssistantError as e:
        return jsonify({'error': str(e)}), 502
    db.session.add(AssistantMessage(user_id=current_user.id, pet_id=pet.id, role='user', content=question))
    db.session.add(AssistantMessage(user_id=current_user.id, pet_id=pet.id, role='assistant', content=reply))
    db.session.commit()
    return jsonify({'reply': reply, 'remaining': ai.remaining(current_user, 'chat')})


@care_bp.route('/ask/<int:pet_id>/clear', methods=['POST'])
@login_required
def ask_clear(pet_id):
    pet = _own_pet_or_404(pet_id)
    AssistantMessage.query.filter_by(user_id=current_user.id, pet_id=pet.id).delete()
    db.session.commit()
    return redirect(url_for('care.ask_page', pet=pet.id))


# ---------------------------------------------------------------- 📸 Food label / meal plan scan

@care_bp.route('/care/pet/<int:pet_id>/scan', methods=['POST'])
@login_required
def scan_food(pet_id):
    from app.services import assistant as ai
    from app.services import food_scan
    pet = _own_pet_or_404(pet_id)
    if not ai.is_configured():
        return jsonify({'error': 'Photo scanning needs the AI key — add ANTHROPIC_API_KEY to .env.'}), 503
    photo = request.files.get('photo')
    if not photo or not photo.filename:
        return jsonify({'error': 'Choose or take a photo first.'}), 400
    blocked = ai.reserve(current_user, 'scan')       # atomic: counts and reserves in one step
    if blocked:
        return jsonify({'error': blocked[1]}), blocked[0]
    try:
        extracted = food_scan.extract(photo)
    except ai.AssistantError as e:
        return jsonify({'error': str(e)}), 502
    except Exception:
        return jsonify({'error': 'That file couldn\'t be opened as an image. Try a JPG or PNG photo.'}), 400
    return jsonify({'extracted': extracted, 'analysis': food_scan.analyse(pet, extracted)})


@care_bp.route('/care/pet/<int:pet_id>/scan/apply', methods=['POST'])
@login_required
def scan_apply(pet_id):
    pet = _own_pet_or_404(pet_id)
    f = request.form
    done = []
    kcal = _float(f.get('kcal'), 1, 10000)
    if kcal and f.get('unit') in ('cup', '100g', 'can', 'pouch'):
        pet.food_kcal, pet.food_unit = kcal, f.get('unit')
        done.append(_t('calories saved to the nutrition plan'))
    def _same(fs, food, amount, times):
        return (fs.food_name, fs.amount, [t for t in (fs.time_1, fs.time_2, fs.time_3) if t]) == (food, amount, times)

    if f.get('add_plan') and f.get('food_name') and f.get('amount'):
        times = [t for t in request.form.getlist('times') if re.match(r'^\d{1,2}:\d{2}$', t or '')][:3] or ['08:00', '18:00']
        food, amount = f['food_name'][:100], f['amount'][:50]
        try:
            ingredients = json.loads(f.get('ingredients_json') or '[]')
        except ValueError:
            ingredients = []
        ingredients = [str(i) for i in ingredients][:60] if isinstance(ingredients, list) else []
        from app.services import food_scan
        check = food_scan.analyse(pet, {'kind': 'food_label', 'readable': True, 'confidence': 'high',
                                        'ingredients': ingredients, 'product_name': food, 'meals': []})
        # allergens and toxins — including caution-level ones such as garlic or onion (shown as info)
        risky = any(w[0] in ('⚠️', '☠️') for w in check['warnings']) or any(i[0] == '🟡' for i in check['info'])
        if risky and not f.get('confirm_risky'):
            flash(_t('This food contains something %(name)s is allergic to or that is toxic. Tick "Add anyway" only after checking with your vet.',
                     name=pet.name), 'error')
            return redirect(url_for('care.hub', pet_id=pet.id, tab='nutrition'))
        existing = FeedingSchedule.query.filter_by(pet_id=pet.id).all()
        if f.get('replace_plan'):
            for fs in existing:
                if not _same(fs, food, amount, times):
                    db.session.delete(fs)
            existing = [fs for fs in existing if _same(fs, food, amount, times)]
        if not any(_same(fs, food, amount, times) for fs in existing):      # idempotent: no duplicates
            db.session.add(FeedingSchedule(
                pet_id=pet.id, food_name=food, food_type=f.get('food_type') or None, amount=amount,
                frequency={1: 'Once daily', 2: 'Twice daily', 3: 'Three times daily'}.get(len(times), 'Daily'),
                time_1=times[0], time_2=times[1] if len(times) > 1 else None, time_3=times[2] if len(times) > 2 else None))
        done.append(_t('meal plan added to Today'))
    if f.get('meals_json') and f.get('add_meals'):
        try:
            meals = json.loads(f['meals_json'])
        except ValueError:
            meals = []
        meals = [m for m in meals if isinstance(m, dict) and m.get('food') and m.get('amount')][:6] if isinstance(meals, list) else []
        meals = [dict(m, food=str(m['food']), amount=str(m['amount'])) for m in meals]
        # Never trust the browser: re-check the meal text for allergens/toxins on the server.
        from app.services import food_scan
        check = food_scan.analyse(pet, {'kind': 'meal_plan', 'readable': True, 'confidence': 'high',
                                        'meals': meals, 'ingredients': []})
        if check['block_meals'] and not f.get('confirm_risky'):
            flash(_t('These meals contain something %(name)s is allergic to or that is toxic. Tick "Add anyway" only after checking with your vet.',
                     name=pet.name), 'error')
            meals = []
        existing = FeedingSchedule.query.filter_by(pet_id=pet.id).all()
        added = 0
        for m in meals:
            raw_t = str(m.get('time') or '')
            t = raw_t if re.match(r'^\d{1,2}:\d{2}$', raw_t) else None
            t = t.zfill(5) if t else None
            food, amount = str(m['food'])[:100], str(m['amount'])[:50]
            if any(_same(fs, food, amount, [t] if t else []) for fs in existing):
                continue
            db.session.add(FeedingSchedule(pet_id=pet.id, food_name=food, amount=amount, frequency='Once daily', time_1=t))
            added += 1
        if added:
            done.append(_t('%(n)s meals added to Today', n=added))
    db.session.commit()
    flash((_t('Done: %(list)s.', list=', '.join(done))) if done else _t('Nothing to apply.'), 'success' if done else 'info')
    return redirect(url_for('care.hub', pet_id=pet.id, tab='routine' if (f.get('add_plan') or f.get('add_meals')) else 'nutrition'))


# ---------------------------------------------------------------- PWA

@care_bp.route('/sw.js')
def service_worker():
    """Serve the service worker with a cache version derived from the content it caches, so an
    updated Safety Center (or app) replaces the old offline copy automatically."""
    import hashlib
    here = os.path.dirname(os.path.dirname(__file__))
    with open(os.path.join(here, 'static', 'pwa', 'sw.js'), encoding='utf-8') as fh:
        body = fh.read()
    h = hashlib.sha1()
    for rel in ('static/pwa/sw.js', 'templates/care/safety.html', 'templates/care/offline.html',
                'templates/base.html', 'services/safety_data.py', '../translations/zh/LC_MESSAGES/messages.mo'):
        path = os.path.join(here, rel)
        if os.path.exists(path):
            with open(path, 'rb') as fh:
                h.update(fh.read())
    body = body.replace("const VERSION = 'pawpal-v2';", f"const VERSION = 'pawpal-{h.hexdigest()[:10]}';")
    resp = Response(body, mimetype='application/javascript')
    resp.headers['Cache-Control'] = 'no-cache'
    resp.headers['Service-Worker-Allowed'] = '/'
    return resp


@care_bp.route('/offline')
def offline():
    return render_template('care/offline.html')


# ---------------------------------------------------------------- Demo

@care_bp.route('/demo', methods=['GET', 'POST'])
def demo():
    """GET shows a confirmation page; only POST switches accounts (a link can't silently log you in/out)."""
    if os.environ.get('PAWPAL_DEMO', '1').lower() in ('0', 'false', 'no'):
        abort(404)
    if request.method == 'GET':
        return render_template('care/demo_confirm.html')
    from app.services.demo import get_or_create_demo_user
    user = get_or_create_demo_user()
    login_user(user)
    flash(_t('Welcome to the demo! Everything here is sample data — tick things off, explore, break stuff.'), 'info')
    return redirect(url_for('care.today'))
