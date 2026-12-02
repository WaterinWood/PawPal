"""Ask PawPal — an optional AI assistant that knows the pet's records.

Uses the official Anthropic SDK. It is switched on when credentials are available
(ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN in the environment / .env). Without them the
rest of PawPal works as normal and the assistant page explains how to enable it.
"""
import os
from datetime import date, timedelta

from app.models.care import HealthCheckin
from app.models.medication import Medication, FeedingSchedule
from app.models.vaccination import Vaccination
from app.models.appointment import Appointment
from app.services import care_engine as ce
from app.services import insights as ins
from app.timeutil import local_today, local_now  # noqa: F401

MODEL = os.environ.get('PAWPAL_MODEL', 'claude-opus-5-5')
DAILY_LIMIT = int(os.environ.get('PAWPAL_ASSISTANT_DAILY_LIMIT', '30'))       # chat questions per user per day
SCAN_DAILY_LIMIT = int(os.environ.get('PAWPAL_SCAN_DAILY_LIMIT', '10'))         # photo scans per user per day
GLOBAL_DAILY_LIMIT = int(os.environ.get('PAWPAL_GLOBAL_DAILY_LIMIT', '500'))    # all AI requests, all users
HISTORY_TURNS = 12  # messages of history sent with each question

SYSTEM_RULES = """You are PawPal, a warm, practical pet-care assistant inside the PawPal app. You answer
an owner's questions about their own pet, using the pet's records below.

How to answer:
- Be concise: usually 3-8 short sentences or a few bullet points. Plain text; use "- " bullets and
  **bold** sparingly. No headings, no tables.
- Ground answers in the records when relevant ("Luna's weight has dropped about 11% since...") and say
  when the records don't cover something.
- Give specific, actionable steps the owner can take today.

Safety:
- You are not a vet and cannot examine the pet. Never present a diagnosis as certain; offer likely
  explanations and what would help a vet decide.
- If anything suggests an emergency (trouble breathing, collapse, seizures, suspected poisoning,
  bloated belly with retching, a male cat straining to pee, heavy bleeding, a rabbit not eating or
  pooping), start your reply by telling them to contact a vet or emergency clinic now, and include
  the vet's phone number from the records if there is one.
- Never suggest human medicines or doses (paracetamol, ibuprofen, aspirin etc.). Don't change
  prescribed medication doses; tell them to ask their vet.
- Respect recorded allergies in any food or treat suggestion.
- Politely decline questions unrelated to pets or pet care."""


def is_configured():
    """True when the SDK is installed and some credential is present."""
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return bool(os.environ.get('ANTHROPIC_API_KEY') or os.environ.get('ANTHROPIC_AUTH_TOKEN')
                or os.path.isdir(os.path.expanduser('~/.config/anthropic')))


def demo_ai_allowed():
    return os.environ.get('PAWPAL_DEMO_AI', '').lower() in ('1', 'true', 'yes')


def check_quota(user, kind):
    """Return None if the request may go ahead, else (http_status, message)."""
    from app.models.care import AIUsage
    from app.timeutil import utc_start_of_local_day
    if getattr(user, 'is_demo', False) and not demo_ai_allowed():
        return 403, 'AI features are switched off in the shared demo. Create a free account to use them with your own pets.'
    since = utc_start_of_local_day()
    if AIUsage.query.filter(AIUsage.created_at >= since).count() >= GLOBAL_DAILY_LIMIT:
        return 429, 'PawPal has reached today\'s AI budget. Please try again tomorrow.'
    limit = DAILY_LIMIT if kind == 'chat' else SCAN_DAILY_LIMIT
    used = AIUsage.query.filter(AIUsage.user_id == user.id, AIUsage.kind == kind, AIUsage.created_at >= since).count()
    if used >= limit:
        what = 'questions' if kind == 'chat' else 'photo scans'
        return 429, f'You\'ve reached today\'s limit of {limit} {what}. It resets tomorrow.'
    return None


def reserve(user, kind):
    """Reserve one AI request. Insert first, then count (including our own row): if that puts us over
    a limit, delete our row and refuse. Parallel requests can't both slip under a cap — at worst both
    are refused (fails closed). Returns None if allowed, else (http_status, message)."""
    from app import db
    from app.models.care import AIUsage
    from app.timeutil import utc_start_of_local_day
    if getattr(user, 'is_demo', False) and not demo_ai_allowed():
        return 403, 'AI features are switched off in the shared demo. Create a free account to use them with your own pets.'
    row = AIUsage(user_id=user.id, kind=kind)
    db.session.add(row)
    db.session.commit()
    since = utc_start_of_local_day()
    over = None
    if AIUsage.query.filter(AIUsage.created_at >= since).count() > GLOBAL_DAILY_LIMIT:
        over = (429, 'PawPal has reached today\'s AI budget. Please try again tomorrow.')
    else:
        limit = DAILY_LIMIT if kind == 'chat' else SCAN_DAILY_LIMIT
        used = AIUsage.query.filter(AIUsage.user_id == user.id, AIUsage.kind == kind,
                                    AIUsage.created_at >= since).count()
        if used > limit:
            what = 'questions' if kind == 'chat' else 'photo scans'
            over = (429, f'You\'ve reached today\'s limit of {limit} {what}. It resets tomorrow.')
    if over:
        db.session.delete(row)
        db.session.commit()
    return over


def record_usage(user, kind):
    """Count the attempt before calling the API, so failures still count toward the budget."""
    from app import db
    from app.models.care import AIUsage
    db.session.add(AIUsage(user_id=user.id, kind=kind))
    db.session.commit()


def remaining(user, kind):
    from app.models.care import AIUsage
    from app.timeutil import utc_start_of_local_day
    limit = DAILY_LIMIT if kind == 'chat' else SCAN_DAILY_LIMIT
    used = AIUsage.query.filter(AIUsage.user_id == user.id, AIUsage.kind == kind,
                                AIUsage.created_at >= utc_start_of_local_day()).count()
    return max(0, limit - used)


def pet_context(pet, today=None):
    """A compact, factual snapshot of the pet's records for the system prompt."""
    today = today or local_today()
    lines = [f'Name: {pet.name}', f'Species: {pet.species}' + (f' ({pet.breed})' if pet.breed else '')]
    if pet.age_label:
        lines.append(f'Age: {pet.age_label}' + (f', life stage {ce.life_stage(pet)}' if ce.life_stage(pet) else ''))
    if pet.sex:
        lines.append(f'Sex: {pet.sex}' + ({True: ', desexed', False: ', entire'}.get(pet.neutered, '')))
    if pet.size:
        lines.append(f'Size class: {pet.size}')
    if pet.weight:
        lines.append(f'Current weight: {pet.weight} kg')
    trend = ce.weight_trend(pet)
    if trend:
        lines.append(f'Weight trend: {trend["from"]} -> {trend["to"]} kg ({trend["pct"]:+g}%) over {trend["days"]} days')
    if pet.body_condition:
        lines.append(f'Owner-scored body condition: {pet.body_condition}/9')
    nut = ins.nutrition(pet)
    if nut:
        lines.append(f'Estimated energy need: {nut["mer"]} kcal/day ({nut["why"]})')
    if pet.temperament:
        lines.append(f'Temperament: {pet.temperament}')
    if pet.quirks:
        lines.append(f'Owner notes: {pet.quirks}')

    allergies = ce.allergies_for(pet)
    lines.append('Allergies: ' + ('; '.join(f'{a.allergen_name} ({a.allergen_type}, {a.severity}'
                                           + (f', reaction: {a.symptoms}' if a.symptoms else '') + ')'
                                           for a in allergies) if allergies else 'none recorded'))
    meds = ce.current_meds(pet, today)
    lines.append('Current medications: ' + ('; '.join(
        f'{m.name} {m.dosage} {m.frequency}' + (f' for {m.reason}' if m.reason else '')
        + (f' since {m.start_date:%d %b %Y}' if m.start_date else '') for m in meds) if meds else 'none'))
    feeds = FeedingSchedule.query.filter_by(pet_id=pet.id).all()
    if feeds:
        lines.append('Diet: ' + '; '.join(
            f'{f.amount} {f.food_name} at {", ".join(t for t in (f.time_1, f.time_2, f.time_3) if t) or "any time"}'
            + (f' ({f.dietary_restrictions})' if f.dietary_restrictions else '') for f in feeds))
    latest = {}
    for v in Vaccination.query.filter_by(pet_id=pet.id).all():
        k = v.vaccine_name.lower()
        if k not in latest or v.administered_date > latest[k].administered_date:
            latest[k] = v
    if latest:
        lines.append('Vaccinations: ' + '; '.join(
            f'{v.vaccine_name} given {v.administered_date:%d %b %Y}'
            + (f', booster {"OVERDUE since" if v.next_booster_date < today else "due"} {v.next_booster_date:%d %b %Y}'
               if v.next_booster_date else '') for v in latest.values()))
    else:
        lines.append('Vaccinations: none recorded')

    checkins = HealthCheckin.query.filter(HealthCheckin.pet_id == pet.id,
                                          HealthCheckin.checkin_date > today - timedelta(days=14)) \
        .order_by(HealthCheckin.checkin_date).all()
    if checkins:
        def word(table, v):
            return table[v][1].lower() if v in table else '-'
        lines.append('Daily check-ins (last 14 days):')
        for c in checkins:
            lines.append(f'  {c.checkin_date:%d %b}: appetite {word(ins.APPETITE, c.appetite)}, '
                         f'energy {word(ins.ENERGY, c.energy)}, stool {word(ins.STOOL, c.stool)}'
                         + (', vomited' if c.vomited else '') + (f', note: {c.note}' if c.note else ''))
    alerts = ins.checkin_alerts(pet, today)
    if alerts:
        lines.append('Current app alerts: ' + '; '.join(a['title'] for a in alerts))
    from app.services import baseline as bl
    base = bl.for_pet(pet, today)
    if base['normal']:
        usual = []
        for f in ('appetite', 'energy'):
            if f in base['normal']:
                n = base['normal'][f]
                usual.append(f"{f} usually {bl.LEVEL_WORD[f][n['typical']].lower()} ({n['share']}% of days)")
        if 'weight' in base['normal']:
            usual.append(f"weight usually about {base['normal']['weight']['usual']} kg")
        if usual:
            lines.append("This pet's own normal (learned from its earlier check-ins): " + '; '.join(usual))
    for s in base['signals']:
        lines.append(f"Unusual for this pet: {s['title']} ({s['why']})")
    for s in base['handled']:
        lines.append(f"Earlier signal already handled by owner: {s['title']} -> {s['outcome_label']}")
    well = ce.wellness(pet, today)
    lines.append(f'PawPal wellness score: {well["score"]}/100 ({well["grade"]}); '
                 + '; '.join(f'{p["label"]}: {p["note"]}' for p in well['parts']))
    appts = Appointment.query.filter(Appointment.pet_id == pet.id, Appointment.status == 'scheduled').all()
    upcoming = [a for a in appts if a.date.date() >= today]
    if upcoming:
        lines.append('Upcoming vet appointments: ' + '; '.join(f'{a.title} on {a.date:%d %b %Y %H:%M}' for a in upcoming))
    if pet.vet_phone or pet.vet_clinic:
        lines.append(f'Vet: {pet.vet_name or ""} {pet.vet_clinic or ""} {pet.vet_phone or ""}'.strip())
    if pet.lost_mode:
        lines.append(f'NOTE: {pet.name} is currently marked LOST' + (f' near {pet.lost_area}' if pet.lost_area else ''))
    return '\n'.join(lines)


def build_system(pet, language='en'):
    today = local_today()
    lang = ('\n\nThe owner uses the app in Chinese: reply in Simplified Chinese (简体中文), keeping drug and '
            'food names recognisable.') if language == 'zh' else ''
    return [
        {'type': 'text', 'text': SYSTEM_RULES + lang, 'cache_control': {'type': 'ephemeral'}},
        {'type': 'text', 'text': f'Today is {today:%A %d %B %Y}.\n\nPET RECORDS\n' + pet_context(pet, today)},
    ]


class AssistantError(Exception):
    def __init__(self, message, kind='error'):
        super().__init__(message)
        self.kind = kind


def ask(pet, history, question, language='en', client=None):
    """Send the conversation to Claude and return the reply text.

    `history` is a list of {'role', 'content'} dicts (oldest first, text only).
    """
    import anthropic
    try:
        client = client or anthropic.Anthropic(max_retries=2, timeout=90.0)
    except (TypeError, anthropic.AnthropicError):
        raise AssistantError('The AI key is missing or invalid. Check ANTHROPIC_API_KEY in your .env file.', 'config')
    messages = [{'role': m['role'], 'content': m['content']} for m in history[-HISTORY_TURNS:]]
    # the API needs the conversation to start with a user turn
    while messages and messages[0]['role'] != 'user':
        messages.pop(0)
    messages.append({'role': 'user', 'content': question})
    try:
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=build_system(pet, language),
            messages=messages,
            output_config={'effort': 'medium'},
            # If the main model declines a request, the API retries it on a suitable fallback model.
            betas=['server-side-fallback-2026-07-01'],
            fallbacks='default',
        )
    except anthropic.AuthenticationError:
        raise AssistantError('The AI key is missing or invalid. Check ANTHROPIC_API_KEY in your .env file.', 'config')
    except anthropic.PermissionDeniedError:
        raise AssistantError('This API key isn\'t allowed to use the assistant model.', 'config')
    except anthropic.RateLimitError:
        raise AssistantError('The assistant is busy right now. Please try again in a minute.', 'busy')
    except anthropic.APIConnectionError:
        raise AssistantError('Couldn\'t reach the AI service. Check your internet connection.', 'network')
    except anthropic.APIStatusError as e:
        raise AssistantError(f'The AI service returned an error ({e.status_code}). Please try again.', 'error')
    except (TypeError, anthropic.AnthropicError):
        raise AssistantError('The AI service isn\'t set up correctly. Check ANTHROPIC_API_KEY in your .env file.', 'config')

    if response.stop_reason == 'refusal':
        from app.services.care_engine import _t
        return _t("I can't help with that one. For anything about your pet's health, your vet is the best "
                  "person to ask — and if it might be an emergency, call them now.")
    text = '\n'.join(b.text for b in response.content if b.type == 'text').strip()
    if response.stop_reason == 'max_tokens':
        from app.services.care_engine import _t
        text += '\n\n' + _t('(Answer cut short — ask me to continue.)')
    from app.services.care_engine import _t
    return text or _t("Sorry, I didn't get an answer that time. Please try again.")


def suggestions(pet):
    """Starter questions tailored to the pet's records (in the user's language)."""
    from app.services.care_engine import _t
    out = []
    trend = ce.weight_trend(pet)
    if trend and abs(trend['pct']) >= 5:
        out.append(_t('Why might %(name)s be losing weight?', name=pet.name) if trend['pct'] < 0
                   else _t('Why might %(name)s be gaining weight?', name=pet.name))
    for a in ins.checkin_alerts(pet)[:1]:
        out.append(_t('%(alert)s — should I be worried?', alert=a['title']))
    meds = ce.current_meds(pet)
    if meds:
        out.append(_t('What side effects of %(med)s should I watch for?', med=meds[0].name))
    allergies = ce.allergies_for(pet)
    if allergies:
        out.append(_t('Suggest some healthy treats for %(name)s without %(allergen)s.', name=pet.name,
                      allergen=allergies[0].allergen_name.lower()))
    if ce.life_stage(pet) == 'Senior':
        out.append(_t('How can I keep %(name)s comfortable as a senior?', name=pet.name))
    out += {
        'Dog': [_t('How do I stop %(name)s pulling on the lead?', name=pet.name),
                _t('Is it too hot to walk %(name)s at midday?', name=pet.name)],
        'Cat': [_t('How can I get %(name)s to drink more water?', name=pet.name),
                _t('Why does %(name)s knead blankets?', name=pet.name)],
        'Rabbit': [_t('Which greens are safe for %(name)s every day?', name=pet.name),
                   _t("How do I trim %(name)s's nails safely?", name=pet.name)],
    }.get(pet.species, [_t('What does a healthy daily routine look like for %(name)s?', name=pet.name)])
    return out[:5]
