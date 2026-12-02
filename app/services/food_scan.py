"""📸 Scan a pet-food label or a written meal plan.

1. Claude (vision + structured JSON output) reads the photo and extracts facts.
2. Plain Python then does the analysis — calories per meal for *this* pet, allergy and
   toxic-ingredient checks, feeding-guide comparison — so the safety logic is deterministic
   and testable, not left to the model.
PawPal never saves the photo; the web server may briefly spool a large upload to a temporary
file while the request is being handled, as with any upload.
"""
import base64
import io
import json
import re

from PIL import Image, ImageOps

# refuse decompression bombs (a 40-megapixel photo is already far larger than any phone camera)
Image.MAX_IMAGE_PIXELS = 30_000_000

from app.services import assistant as ai
from app.services import care_engine as ce
from app.services.care_engine import _t
from app.services import insights as ins
from app.timeutil import local_today, local_now  # noqa: F401

_num = {'anyOf': [{'type': 'number'}, {'type': 'null'}]}
_str = {'anyOf': [{'type': 'string'}, {'type': 'null'}]}

SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['kind', 'readable', 'confidence', 'product_name', 'brand', 'food_type', 'made_for_species',
                 'life_stage', 'kcal_per_cup', 'kcal_per_kg', 'kcal_per_can_or_pouch', 'can_or_pouch_grams',
                 'protein_pct', 'fat_pct', 'fiber_pct', 'moisture_pct', 'ingredients', 'feeding_guide', 'meals',
                 'notes'],
    'properties': {
        'kind': {'type': 'string', 'enum': ['food_label', 'meal_plan', 'food_photo', 'other']},
        'readable': {'type': 'boolean'},
        'confidence': {'type': 'string', 'enum': ['low', 'medium', 'high']},
        'product_name': _str,
        'brand': _str,
        'food_type': {'anyOf': [{'type': 'string', 'enum': ['dry', 'wet', 'raw', 'treat', 'homemade', 'other']},
                                {'type': 'null'}]},
        'made_for_species': _str,
        'life_stage': _str,
        'kcal_per_cup': _num,
        'kcal_per_kg': _num,
        'kcal_per_can_or_pouch': _num,
        'can_or_pouch_grams': _num,
        'protein_pct': _num,
        'fat_pct': _num,
        'fiber_pct': _num,
        'moisture_pct': _num,
        'ingredients': {'type': 'array', 'items': {'type': 'string'}},
        'feeding_guide': {
            'type': 'array',
            'items': {'type': 'object', 'additionalProperties': False,
                      'required': ['pet_weight_kg', 'amount_per_day', 'unit'],
                      'properties': {'pet_weight_kg': {'type': 'number'}, 'amount_per_day': {'type': 'number'},
                                     'unit': {'type': 'string', 'enum': ['g', 'cup', 'can', 'pouch']}}}},
        'meals': {
            'type': 'array',
            'items': {'type': 'object', 'additionalProperties': False,
                      'required': ['time', 'food', 'amount'],
                      'properties': {'time': _str, 'food': {'type': 'string'}, 'amount': {'type': 'string'}}}},
        'notes': {'type': 'string'},
    },
}

PROMPT = """Read this photo for a pet-care app. It is usually one of:
- food_label: pet food packaging (calorie statement, guaranteed analysis, ingredients, feeding guide)
- meal_plan: a written or printed feeding plan (e.g. from a vet) with meals, amounts and times
- food_photo: a photo of food in a bowl or a dish
- other: anything else

Rules:
- Extract ONLY what is actually visible. Use null (or an empty list) for anything you can't read.
  Never estimate calories from the look of food — for food_photo leave all calorie fields null.
- Calories: copy the label's statement, e.g. "3650 kcal/kg, 380 kcal/cup" -> kcal_per_kg 3650, kcal_per_cup 380.
  Convert kJ to kcal (divide by 4.184) only if no kcal figure is shown.
- Percentages from the guaranteed analysis as plain numbers (crude protein min 26% -> 26).
- ingredients: in label order, as written, up to 40 items.
- feeding_guide: one row per pet weight, converted to kg, amount PER DAY with its unit (g, cup, can, pouch).
  If the guide shows a range, use the middle value.
- meals (meal plans only): each meal with time as HH:MM 24h if shown, the food, and the amount as written.
- notes: one or two short sentences of anything important (e.g. "Kitten formula", "Supplemental feeding only",
  "Text partly unreadable"). Write it in plain English.
- readable=false if the photo is too blurry/dark to read anything useful."""

# Ingredient keywords that are toxic or risky: (keyword, label, level, species it applies to or None=all, why)
TOXIC_KEYWORDS = [
    ('xylitol', 'Xylitol', 'danger', None, 'causes a dangerous drop in blood sugar and liver damage in dogs.'),
    ('birch sugar', 'Xylitol (birch sugar)', 'danger', None, 'is xylitol — dangerous low blood sugar in dogs.'),
    ('grape', 'Grapes', 'danger', None, 'can cause sudden kidney failure.'),
    ('raisin', 'Raisins', 'danger', None, 'can cause sudden kidney failure.'),
    ('sultana', 'Sultanas', 'danger', None, 'can cause sudden kidney failure.'),
    ('currant', 'Currants', 'danger', None, 'can cause sudden kidney failure.'),
    ('chocolate', 'Chocolate', 'danger', None, 'contains theobromine, which is toxic to pets.'),
    ('cocoa', 'Cocoa', 'danger', None, 'contains theobromine, which is toxic to pets.'),
    ('macadamia', 'Macadamia nuts', 'danger', None, 'cause weakness, tremors and fever in dogs.'),
    ('caffeine', 'Caffeine', 'danger', None, 'causes a racing heart, tremors and seizures.'),
    ('coffee', 'Coffee', 'danger', None, 'contains caffeine — racing heart, tremors and seizures.'),
    ('alcohol', 'Alcohol', 'danger', None, 'pets are far more sensitive to alcohol than people.'),
    ('ethanol', 'Alcohol', 'danger', None, 'pets are far more sensitive to alcohol than people.'),
    ('onion', 'Onion', 'caution', None, 'can damage red blood cells (anaemia), especially in cats.'),
    ('garlic', 'Garlic', 'caution', None, 'can damage red blood cells (anaemia), especially in cats.'),
    ('chive', 'Chives', 'caution', None, 'can damage red blood cells (anaemia).'),
    ('leek', 'Leek', 'caution', None, 'can damage red blood cells (anaemia).'),
    ('nutmeg', 'Nutmeg', 'caution', None, 'larger amounts cause disorientation and a fast heart rate.'),
    ('propylene glycol', 'Propylene glycol', 'danger', ['Cat'], 'changes red blood cells in cats and isn\'t allowed in cat food.'),
    ('avocado', 'Avocado', 'danger', ['Rabbit', 'Guinea Pig', 'Bird'], 'contains persin, which is toxic to rabbits and birds.'),
    # Chinese labels
    ('葡萄', 'Grapes', 'danger', None, 'can cause sudden kidney failure.'),
    ('巧克力', 'Chocolate', 'danger', None, 'contains theobromine, which is toxic to pets.'),
    ('可可', 'Cocoa', 'danger', None, 'contains theobromine, which is toxic to pets.'),
    ('木糖醇', 'Xylitol', 'danger', None, 'causes a dangerous drop in blood sugar and liver damage in dogs.'),
    ('洋葱', 'Onion', 'caution', None, 'can damage red blood cells (anaemia), especially in cats.'),
    ('大蒜', 'Garlic', 'caution', None, 'can damage red blood cells (anaemia), especially in cats.'),
]
# Harmless phrases that contain a toxic keyword; removed before matching.
TOXIC_EXCEPTIONS = ['grape seed', 'grapeseed', 'cetyl alcohol', 'stearyl alcohol', 'cetearyl alcohol',
                    'benzyl alcohol', 'sugar alcohol', 'leek-free', '葡萄籽']

# Allergen name -> words that indicate it in an ingredient list
ALLERGEN_SYNONYMS = {
    'chicken': ['chicken', 'poultry', '鸡'], 'poultry': ['chicken', 'poultry', 'turkey', 'duck', '鸡', '鸭', '禽'],
    'turkey': ['turkey', '火鸡'], 'duck': ['duck', '鸭'],
    'beef': ['beef', 'bovine', '牛肉'], 'pork': ['pork', 'porcine', 'ham', 'bacon', '猪'],
    'lamb': ['lamb', 'mutton', '羊'], 'venison': ['venison', 'deer', '鹿'], 'rabbit': ['rabbit', '兔'],
    'fish': ['fish', 'salmon', 'tuna', 'whitefish', 'herring', 'anchovy', 'sardine', 'cod', 'pollock', 'menhaden',
             'trout', 'mackerel', 'ocean', '鱼'],
    'salmon': ['salmon', '三文鱼', '鲑'], 'tuna': ['tuna', '金枪鱼'],
    'seafood': ['shrimp', 'prawn', 'crab', 'lobster', 'krill', 'mussel', 'clam', 'oyster', 'squid', 'fish', '虾', '蟹', '海鲜'],
    'shellfish': ['shrimp', 'prawn', 'crab', 'lobster', 'krill', 'mussel', 'clam', 'oyster', '虾', '蟹', '贝'],
    'egg': ['egg', '蛋'], 'dairy': ['milk', 'cheese', 'whey', 'lactose', 'casein', 'yogurt', 'yoghurt', 'butter', '奶', '乳'],
    'milk': ['milk', 'whey', 'lactose', 'casein', '奶', '乳'], 'lactose': ['milk', 'whey', 'lactose', '乳糖'],
    'wheat': ['wheat', 'gluten', '小麦', '麸'], 'gluten': ['wheat', 'gluten', 'barley', 'rye', 'spelt', '麸质', '小麦'],
    'grain': ['wheat', 'barley', 'oat', 'rye', 'rice', 'corn', 'maize', 'sorghum', 'millet', 'spelt', 'gluten', 'grain',
              '谷', '麦', '米', '玉米'],
    'corn': ['corn', 'maize', '玉米'], 'soy': ['soy', 'soya', 'soybean', '大豆', '黄豆'], 'rice': ['rice', '米'],
    'barley': ['barley', '大麦'], 'oat': ['oat', '燕麦'], 'potato': ['potato', '土豆', '马铃薯'], 'pea': ['pea', '豌豆'],
    'peanut': ['peanut', '花生'],
}
ALLERGEN_ALIASES = {'grains': 'grain', 'cereal': 'grain', 'cereals': 'grain', 'eggs': 'egg', 'peas': 'pea',
                    'oats': 'oat', 'soya': 'soy', 'potatoes': 'potato', 'peanuts': 'peanut', 'milk products': 'dairy'}
ZH_ALLERGENS = {'鸡肉': 'chicken', '鸡': 'chicken', '牛肉': 'beef', '猪肉': 'pork', '羊肉': 'lamb', '鱼': 'fish',
                '三文鱼': 'salmon', '金枪鱼': 'tuna', '鸭': 'duck', '火鸡': 'turkey', '鸡蛋': 'egg', '蛋': 'egg',
                '牛奶': 'dairy', '乳制品': 'dairy', '奶': 'dairy', '小麦': 'wheat', '麸质': 'gluten', '谷物': 'grain',
                '玉米': 'corn', '大豆': 'soy', '黄豆': 'soy', '海鲜': 'seafood', '虾': 'shellfish', '花生': 'peanut'}
GENERIC_WORDS = {'meat', 'protein', 'proteins', 'meal', 'powder', 'fat', 'product', 'products', 'by', 'and', 'allergy',
                 'food', 'foods', 'raw', 'cooked', 'fresh'}

SPECIES_WORDS = {
    'Dog': {'dog', 'dogs', 'puppy', 'puppies', 'canine', '狗', '犬', '幼犬'},
    'Cat': {'cat', 'cats', 'kitten', 'kittens', 'feline', '猫', '幼猫'},
    'Rabbit': {'rabbit', 'rabbits', 'bunny', 'bunnies', '兔'},
    'Guinea Pig': {'guinea', 'cavy', '豚鼠'},
}

# Plausible calorie densities; readings outside these are almost certainly misreads.
KCAL_PER_KG_RANGE = {'dry': (2500, 5600), 'wet': (500, 2000), 'raw': (800, 3500), 'treat': (1500, 6000),
                     'homemade': (400, 4000), None: (400, 6000), 'other': (400, 6000)}
KCAL_PER_CUP_RANGE = (100, 750)
KCAL_PER_CAN_RANGE = (20, 1200)


def _prepare_image(file_storage):
    """Downscale + re-encode the upload to a JPEG suitable for the API (in memory only)."""
    import warnings
    with warnings.catch_warnings():
        # treat Pillow's decompression-bomb *warning* as an error, not just the hard limit
        warnings.simplefilter('error', Image.DecompressionBombWarning)
        img = Image.open(file_storage.stream)
        if img.format == 'JPEG':
            img.draft('RGB', (1568, 1568))          # decode JPEGs at reduced size: far less memory
        img.thumbnail((1568, 1568))
        img = ImageOps.exif_transpose(img).convert('RGB')
    buf = io.BytesIO()
    img.save(buf, 'JPEG', quality=88)
    return base64.standard_b64encode(buf.getvalue()).decode('ascii')


def extract(file_storage, client=None):
    """Send the photo to Claude and return the extracted dict."""
    import anthropic
    data = _prepare_image(file_storage)
    try:
        client = client or anthropic.Anthropic(max_retries=2, timeout=120.0)
    except (TypeError, anthropic.AnthropicError):
        raise ai.AssistantError('The AI key is missing or invalid. Check ANTHROPIC_API_KEY in your .env file.', 'config')
    try:
        response = client.beta.messages.create(
            model=ai.MODEL,
            max_tokens=16000,
            messages=[{'role': 'user', 'content': [
                {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg', 'data': data}},
                {'type': 'text', 'text': PROMPT},
            ]}],
            output_config={'effort': 'medium', 'format': {'type': 'json_schema', 'schema': SCHEMA}},
            betas=['server-side-fallback-2026-07-01'],
            fallbacks='default',
        )
    except anthropic.AuthenticationError:
        raise ai.AssistantError('The AI key is missing or invalid. Check ANTHROPIC_API_KEY in your .env file.', 'config')
    except anthropic.RateLimitError:
        raise ai.AssistantError('The scanner is busy right now. Please try again in a minute.', 'busy')
    except anthropic.APIConnectionError:
        raise ai.AssistantError('Couldn\'t reach the AI service. Check your internet connection.', 'network')
    except anthropic.APIStatusError as e:
        raise ai.AssistantError(f'The AI service returned an error ({e.status_code}). Please try again.', 'error')
    except (TypeError, anthropic.AnthropicError):
        raise ai.AssistantError('The AI service isn\'t set up correctly. Check ANTHROPIC_API_KEY in your .env file.', 'config')
    if response.stop_reason == 'refusal':
        raise ai.AssistantError('This photo couldn\'t be read. Try a clear photo of a food label or meal plan.', 'refusal')
    text = next((b.text for b in response.content if b.type == 'text'), '')
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        raise ai.AssistantError('The scan came back incomplete. Please try again with a closer photo.', 'error')
    return data


def _norm(text):
    """Lower-case and drop harmless phrases that contain toxic keywords."""
    t = (text or '').lower()
    for phrase in TOXIC_EXCEPTIONS:
        t = t.replace(phrase, ' ')
    return t


def _has_cjk(s):
    return any('\u3400' <= ch <= '\u9fff' for ch in s)


def _term_in(term, text):
    """Whole-word match (plurals allowed) for Latin terms; substring for Chinese terms."""
    if _has_cjk(term):
        return term in text
    return re.search(r'\b' + re.escape(term) + r'(s|es)?\b', text) is not None


def resolve_allergen(name):
    """Return (search terms, known) for an allergen name typed by the owner, in English or Chinese.
    `known` is False when we can only fall back on the literal words (then we never claim "not found")."""
    n = (name or '').strip().lower()
    terms, known = set(), False

    def add(key):
        nonlocal known
        key = ALLERGEN_ALIASES.get(key, key)
        if key in ALLERGEN_SYNONYMS:
            terms.update(ALLERGEN_SYNONYMS[key])
            known = True
    add(n)
    for zh, key in ZH_ALLERGENS.items():
        if zh in n:
            add(key)
    words = [w for w in re.findall(r'[a-z]+', n) if w not in GENERIC_WORDS]
    for w in words:
        add(w)
        add(w.rstrip('s'))
    if not known:
        terms.update(w for w in words if len(w) >= 3)
        if _has_cjk(n):
            terms.add(n)
    return sorted(terms), known


def detect_species(target):
    t = (target or '').lower()
    words = set(re.findall(r'[a-z]+', t))
    found = {sp for sp, ws in SPECIES_WORDS.items() if words & ws or any(_has_cjk(w) and w in t for w in ws)}
    return found


def _check_calories(x, out):
    """Validate calorie figures; drop and warn about implausible ones."""
    ftype = x.get('food_type')
    lo, hi = KCAL_PER_KG_RANGE.get(ftype, KCAL_PER_KG_RANGE[None])
    checks = [('kcal_per_kg', (lo, hi), 'kcal/kg'), ('kcal_per_cup', KCAL_PER_CUP_RANGE, 'kcal/cup'),
              ('kcal_per_can_or_pouch', KCAL_PER_CAN_RANGE, 'kcal per can/pouch')]
    clean = dict(x)
    for field, (a, b), unit in checks:
        v = x.get(field)
        if v is None:
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            clean[field] = None
            continue
        if not (a <= v <= b):
            clean[field] = None
            out['warnings'].append(('🔢', _t('Calories look wrong'),
                                    _t('The reading "%(v)s %(unit)s" is outside the normal range for this kind of food '
                                       '(%(lo)s–%(hi)s). Check the label and type the calories in by hand.',
                                       v=f'{v:g}', unit=unit, lo=f'{a:g}', hi=f'{b:g}')))
    return clean


def _interpolate_guide(guide, weight):
    """Feeding-guide amount for `weight`, interpolated between the bag's rows of the same unit."""
    rows = sorted(guide, key=lambda g: g['pet_weight_kg'])
    if weight <= rows[0]['pet_weight_kg']:
        r = rows[0]
        return r['amount_per_day'] * (weight / r['pet_weight_kg']) ** 0.75
    if weight >= rows[-1]['pet_weight_kg']:
        r = rows[-1]
        return r['amount_per_day'] * (weight / r['pet_weight_kg']) ** 0.75
    for lo, hi in zip(rows, rows[1:]):
        if lo['pet_weight_kg'] <= weight <= hi['pet_weight_kg']:
            span = hi['pet_weight_kg'] - lo['pet_weight_kg'] or 1
            f = (weight - lo['pet_weight_kg']) / span
            return lo['amount_per_day'] + f * (hi['amount_per_day'] - lo['amount_per_day'])
    return rows[-1]['amount_per_day']


def analyse(pet, x):
    """Turn extracted label data into pet-specific results. Pure Python."""
    confidence = x.get('confidence') or 'medium'
    meals = [m for m in (x.get('meals') or []) if isinstance(m, dict)]
    out = {'kind': x.get('kind'), 'warnings': [], 'good': [], 'info': [], 'portion': None, 'calorie': None,
           'guide_compare': None, 'meals': meals, 'block_meals': False, 'confidence': confidence}
    if not x.get('readable', True) or x.get('kind') == 'other':
        out['meals'] = []                       # nothing from an unreadable photo can be applied
        out['warnings'].append(('📷', _t("Couldn't read a food label or meal plan"),
                                _t('Try again in good light, close enough that the small print is sharp.')))
        return out
    x = _check_calories(x, out)
    ingredients = [str(i) for i in (x.get('ingredients') or []) if i]
    # Everything that describes what the pet will eat gets checked: ingredients, meal lines, product name.
    sources = [('ingredient', i) for i in ingredients] + [('meal', str(m.get('food') or '')) for m in meals]
    if x.get('product_name'):
        sources.append(('product', str(x['product_name'])))
    normed = [(kind, raw, _norm(raw)) for kind, raw in sources if raw]

    # --- calorie density → our unit
    cal = None
    if x.get('kcal_per_kg'):      # grams on a scale are the most accurate way to portion
        cal = {'kcal': round(float(x['kcal_per_kg']) / 10, 1), 'unit': '100g', 'label': f'{x["kcal_per_kg"]:g} kcal/kg'}
        if x.get('kcal_per_cup'):
            cal['label'] += f' · {x["kcal_per_cup"]:g} kcal/cup'
    elif x.get('kcal_per_cup'):
        cal = {'kcal': float(x['kcal_per_cup']), 'unit': 'cup', 'label': f'{x["kcal_per_cup"]:g} kcal per cup'}
    elif x.get('kcal_per_can_or_pouch'):
        cal = {'kcal': float(x['kcal_per_can_or_pouch']), 'unit': 'can', 'label': f'{x["kcal_per_can_or_pouch"]:g} kcal per can/pouch'}
    out['calorie'] = cal

    # --- species match (whole words: "kittens" is cat food, "small breed" is not "all")
    found = detect_species(x.get('made_for_species'))
    if found and pet.species not in found and pet.species in SPECIES_WORDS:
        msg = _t('This looks like food made for %(target)s, not for a %(species)s.', target=x['made_for_species'],
                 species=_t(pet.species))
        if pet.species == 'Cat' and 'Dog' in found:
            msg += ' ' + _t('Dog food lacks taurine and other nutrients cats need — not suitable as a main diet.')
        out['warnings'].append(('🔀', _t('Different species'), msg))
    stage = (x.get('life_stage') or '').lower()
    pet_stage = ce.life_stage(pet) or ''
    if stage and ('puppy' in stage or 'kitten' in stage or 'growth' in stage) and pet_stage in ('Adult', 'Mature adult', 'Senior'):
        out['info'].append(('ℹ️', _t('Growth formula'), _t('This is a %(stage)s food — richer than %(name)s needs as an adult.',
                                                         stage=x['life_stage'], name=pet.name)))

    meal_hit = False
    # --- allergies (deterministic matching)
    for a in ce.allergies_for(pet):
        if (a.allergen_type or 'Food') not in ('Food', 'Other'):
            continue
        terms, known = resolve_allergen(a.allergen_name)
        hits = [(kind, raw) for kind, raw, t in normed if any(_term_in(w, t) for w in terms)]
        if hits:
            meal_hit = meal_hit or any(k == 'meal' for k, _ in hits)
            out['warnings'].append(('⚠️', _t('Contains %(allergen)s — %(name)s is allergic', allergen=a.allergen_name, name=pet.name),
                                    _t('Found in: %(where)s. Recorded reaction: %(reaction)s.',
                                       where=', '.join(r for _, r in hits[:5]), reaction=a.symptoms or _t(a.severity or ''))))
        elif not known:
            out['info'].append(('❔', _t('Couldn\'t check "%(allergen)s" automatically', allergen=a.allergen_name),
                                _t("PawPal doesn't recognise this allergen name, so read the ingredient list yourself.")))
        elif normed and confidence != 'low':
            out['good'].append(('✅', _t('No %(allergen)s found in the ingredients', allergen=a.allergen_name.lower()),
                                _t('Always double-check the full pack — "animal fat" or "digest" can hide sources.')))

    # --- toxic ingredients
    seen = set()
    toxin_hits = 0
    for kw, label, level, species, why in TOXIC_KEYWORDS:
        if (species and pet.species not in species) or label in seen:
            continue
        hits = [(kind, raw) for kind, raw, t in normed if _term_in(kw, t)]
        if not hits:
            continue
        seen.add(label)
        toxin_hits += 1
        meal_hit = meal_hit or any(k == 'meal' for k, _ in hits)
        where = ', '.join(r for _, r in hits[:3])
        if level == 'danger':
            out['warnings'].append(('☠️', _t('%(label)s found', label=_t(label)),
                                    _t("%(label)s %(why)s Found in: %(where)s. Don't feed this — check with your vet.",
                                       label=_t(label), why=_t(why), where=where)))
        else:
            out['info'].append(('🟡', _t('Contains %(label)s', label=_t(label).lower()),
                                _t('%(label)s %(why)s Found in: %(where)s. Worth asking your vet about.',
                                   label=_t(label), why=_t(why), where=where)))
    out['block_meals'] = meal_hit

    # --- portion for this pet
    nut = ins.nutrition(pet)
    if nut and cal:
        per_day_units = (nut['mer'] - nut['treats']) / cal['kcal']
        n_meals = 2   # the plan offered after a scan has two meals (it replaces the current plan by default)
        portion = {'mer': nut['mer'], 'meals': n_meals, 'unit': cal['unit'], 'per_day': round(per_day_units, 2),
                   'per_meal': round(per_day_units / n_meals, 2)}
        if cal['unit'] == '100g':
            portion['grams_day'] = round(per_day_units * 100)
            portion['grams_meal'] = round(per_day_units * 100 / n_meals)
            if x.get('kcal_per_cup'):
                portion['cups_meal'] = round((nut['mer'] - nut['treats']) / x['kcal_per_cup'] / n_meals, 2)
        out['portion'] = portion
        # --- compare with the bag's feeding guide (interpolated between rows of one unit)
        guide = [g for g in (x.get('feeding_guide') or []) if isinstance(g, dict)
                 and g.get('pet_weight_kg') and g.get('amount_per_day')]
        if guide and pet.weight:
            per_unit = {'g': (x.get('kcal_per_kg') or 0) / 1000, 'cup': x.get('kcal_per_cup'),
                        'can': x.get('kcal_per_can_or_pouch'), 'pouch': x.get('kcal_per_can_or_pouch')}
            unit = next((u for u in ('g', 'cup', 'can', 'pouch') if per_unit.get(u) and any(r['unit'] == u for r in guide)), None)
            if unit:
                rows = [r for r in guide if r['unit'] == unit]
                amount = _interpolate_guide(rows, pet.weight)
                kcal_guide = amount * per_unit[unit]
                diff = round(100 * (kcal_guide - nut['mer']) / nut['mer'])
                out['guide_compare'] = {'amount': round(amount, 1), 'unit': unit, 'weight': pet.weight,
                                        'kcal': round(kcal_guide), 'diff': diff,
                                        'grams': round(amount) if unit == 'g' else None}
                if diff > 20:
                    out['info'].append(('📦', _t('The bag suggests ~%(n)s%% more than PawPal', n=diff),
                                        _t("Pack guides are written for active, intact animals. Going by %(name)s's profile "
                                           "is usually closer — then adjust by body condition.", name=pet.name)))
                elif diff < -20:
                    out['info'].append(('📦', _t('The bag suggests ~%(n)s%% less than PawPal', n=-diff),
                                        _t('Watch weight and body condition for a few weeks and adjust.')))
    elif cal and not pet.weight:
        out['info'].append(('⚖️', _t('Add a weight to get portions'),
                            _t("Log %(name)s's weight to calculate grams or cups per meal.", name=pet.name)))

    # --- nutrition notes
    fat = x.get('fat_pct')
    if isinstance(fat, (int, float)) and fat >= 20 and pet.species == 'Dog':
        out['info'].append(('🥓', _t('High fat (%(n)s%%)', n=f'{fat:g}'),
                            _t('Rich foods can trigger pancreatitis in sensitive dogs; fine for active dogs.')))
    if x.get('kind') == 'food_photo':
        out['info'].append(('🍲', _t("Calories can't be read from a bowl photo"),
                            _t("Portion size and recipe aren't visible. Scan the food's label instead for accurate portions.")))
    if confidence == 'low':
        out['good'] = []
        out['info'].insert(0, ('🔎', _t('Hard-to-read photo — check the numbers'),
                               _t('Some of the label was unclear. Compare the calories and ingredients with the pack before saving.')))
    elif not out['warnings'] and not toxin_hits and normed:   # a caution (e.g. garlic) also rules out the green tick
        out['good'].insert(0, ('👍', _t('No known toxic ingredients spotted'), _t('Based on the ingredients we could read.')))
    return out
