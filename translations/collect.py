"""List every msgid PawPal needs: _() literals in templates + labels generated in Python."""
import glob
import re
import sys

sys.path.insert(0, '.')


def template_ids():
    ids = []
    pat = re.compile(r"""_\(\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")""")
    for path in sorted(glob.glob('app/templates/**/*.html', recursive=True)):
        for m in pat.finditer(open(path, encoding='utf-8').read()):
            s = (m.group(1) if m.group(1) is not None else m.group(2)).replace("\\'", "'").replace('\\"', '"')
            ids.append(s)
    return ids


def python_ids():
    from app.services import care_engine as ce, insights as ins, safety_data as sd
    ids = [s[1] for s in ce.SLOTS]
    for basics in list(ce.SPECIES_BASICS.values()) + [ce.DEFAULT_BASICS]:
        for _k, title, _i, _s, detail in basics:
            ids += [title, detail]
    ids += ['Puppy', 'Kitten', 'Kit', 'Adult', 'Mature adult', 'Senior', 'Life stage']
    for tips in ce.STAGE_TIPS.values():
        ids += tips
    ids += ['Vaccinations', 'Daily routine', 'Activity', 'Vet check-ups', 'Weight tracking',
            'No vaccinations recorded yet', 'All vaccinations current', 'No standard target for this species',
            'Seen by a vet in the last 12 months', 'Vet visit booked', 'No vet visit in the last 12 months', 'No weigh-ins yet',
            'Thriving', 'Doing well', 'Needs attention', "Let's catch up",
            'Add vaccination history', 'So we can remind you before boosters are due.',
            "Tick off today's routine", 'Consistency is the single biggest wellness lever.',
            'Book a yearly wellness exam', 'Most problems are cheaper caught early.',
            'Log a weigh-in', 'Monthly weights reveal problems months before you can see them.',
            'Finish the pet passport', 'Add vet & emergency contacts so sitters and finders can reach help.',
            "Do today's 10-second check-in", 'Appetite, energy and poop — patterns catch problems early.',
            'Today', 'Tomorrow', 'Yesterday', '%(n)s days ago',
            'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday',
            'Good morning', 'Good afternoon', 'Good evening', 'Up late']
    for table in (ins.APPETITE, ins.ENERGY, ins.STOOL):
        ids += [v[1] for v in table.values()]
    for b in [('First tick', 'Complete your first care task'), ('On a roll', 'Reach a 3-day streak'),
              ('Week warrior', 'Reach a 7-day streak'), ('Unstoppable', 'Reach a 30-day streak'),
              ('Century', 'Tick off 100 care tasks'), ('Daily detective', 'Log 7 health check-ins for a pet'),
              ('Weight watcher', 'Log 3 weigh-ins for a pet'), ('Adventurer', 'Log 10 activities'),
              ('Passport pro', 'Add vet, emergency contact and temperament'),
              ('Fully protected', 'Every dog & cat has vaccines on record, none overdue'),
              ('Trusted sitter', 'A sitter ticked a task using your sitter link'),
              ('Prepared owner', 'Write a question for your next vet visit')]:
        ids += list(b)
    ids += [v['label'] for v in sd.LEVELS.values()]
    for item in sd.ITEMS:
        ids += [item['name'], item['why']] + ([item['todo']] if item['todo'] else [])
    for x in sd.SYMPTOMS:
        ids += [x['label'], x['group']]
    for v in sd.TRIAGE_ADVICE.values():
        ids += [v['title']] + v['steps']
    ids += ['Because', 'Find nearest clinic', 'Nothing found for',
            "If your pet ate something you're unsure about, call your vet or a poison line.",
            'Food', 'Plant', 'Household', 'Medicine', 'All',
            'Breakfast', 'Dinner', 'Supper', 'Meal', '%(meal)s: %(amount)s %(food)s', 'at %(time)s', ' (dose %(n)s of %(total)s)',
            'Give %(name)s %(dose)s', 'Overdue since %(date)s', 'Overdue: %(names)s', 'Book %(vaccine)s booster', 'It was due %(date)s.',
            '%(vaccine)s booster due %(date)s', 'Schedule %(vaccine)s booster', 'Due in %(n)s days.',
            '%(pct)s%% of routine tasks done over the past week', '%(m)s of %(t)s active minutes this week', 'Log more activity',
            '%(n)s more minutes this week hits the target.', 'Last weighed %(date)s', 'Discuss weight change with your vet',
            '%(pct)s%% in %(days)s days is more than normal drift.', 'Time for a weigh-in', 'Last one was %(n)s days ago.',
            'Refill %(name)s', 'Runs out %(when)s (%(date)s).', 'today', 'in %(n)s days', '%(vaccine)s booster', 'Overdue', 'Due',
            '%(name)s turns %(n)s!', 'Birthday', '%(name)s runs out', '%(n)s doses left',
            '%(name)s is eating less or not pooping today', "%(name)s's appetite has been low %(n)s of the last 3 days",
            'Low energy on %(n)s of the last 5 days', 'Vomited on %(n)s days this week',
            'Several significant signs together', 'Very young pets dehydrate and decline quickly',
            'Seniors hide illness well', 'Several signs at once', 'Small herbivores can develop GI stasis within hours',
            '🌟 Overview', '🩺 Check-ins', '🍽️ Routine & meds', '💉 Vaccines & allergies', '⚖️ Weight',
            '🥣 Nutrition', '🪪 Passport & sitter',
            'Today checklist', 'Meals, meds and walks at the right time — with a streak to keep you going.',
            'Wellness score', 'Five clear factors, plus the next best thing to do.', 'Pet passport & lost mode',
            'A QR profile for vets and sitters that turns into a LOST poster in one tap.', 'Safety Center',
            '“Can my dog eat this?” and an emergency symptom checker.']
    return ids


def python_call_ids():
    """Every literal passed to _t(...), _(...) or gettext(...) in app/**/*.py (ast handles
    implicit string concatenation across lines)."""
    import ast
    ids = []
    for path in sorted(glob.glob('app/**/*.py', recursive=True)):
        tree = ast.parse(open(path, encoding='utf-8').read(), filename=path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and node.args:
                f = node.func
                name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ''
                arg = node.args[0]
                if name in ('_t', '_', 'gettext') and isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    ids.append(arg.value)
    return ids


def value_ids():
    """Strings that reach _() as variables (labels kept in data structures)."""
    from app.services.food_scan import TOXIC_KEYWORDS
    ids = []
    for _kw, label, _lvl, _sp, why in TOXIC_KEYWORDS:
        ids += [label, why]
    ids += ['puppy under 4 months', 'growing puppy', 'weight-loss plan (at ideal weight)', 'weight gain', 'working dog',
            'very active', 'senior / low activity', 'neutered adult', 'intact adult',
            'adult (desexed status unknown — assumed desexed)', 'growing kitten', 'indoor / low activity',
            'Male', 'Female', 'Mild', 'Moderate', 'Severe', 'cup', '100g', 'can', 'pouch', 'Hamster', 'Bird', 'Fish',
            'yesterday', 'Please log in to access this page.', '%(n)s month', '%(n)s months', '%(n)s year', '%(n)s years',
            'neutered', 'spayed', 'Low — couch potato / indoor', 'High — very active', 'Working / sport dog', 'Emaciated',
            'Very thin', 'Thin', 'Lean (ideal)', 'Ideal', 'Slightly heavy', 'Overweight', 'Obese', 'Severely obese', '100 g',
            'Small', 'Medium', 'Large', 'Giant']
    return ids


def all_ids():
    seen, out = set(), []
    for s in template_ids() + python_ids() + python_call_ids() + value_ids():
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


if __name__ == '__main__':
    ids = all_ids()
    print(len(ids))
