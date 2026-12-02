"""Helper used once to mark template text for translation: wrap(path, [(old, new), ...]).
Fails loudly if a snippet isn't found, so nothing is silently skipped."""
import sys


def wrap(path, pairs):
    s = open(path, encoding='utf-8').read()
    missing = []
    for old, new in pairs:
        if old not in s:
            missing.append(old[:70])
            continue
        s = s.replace(old, new)
    open(path, 'w', encoding='utf-8').write(s)
    if missing:
        print(f'{path}: NOT FOUND ->', *missing, sep='\n   ', file=sys.stderr)
    else:
        print(f'{path}: {len(pairs)} ok')
