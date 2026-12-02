"""List visible English text in templates that isn't wrapped in _() yet (developer helper)."""
import re
import sys

TAG_TEXT = re.compile(r'>([^<>{}]*[A-Za-z][^<>{}]*)<')
ATTR = re.compile(r'(?:placeholder|title|aria-label|alt)="([^"{}]*[A-Za-z][^"{}]*)"')


def scan(path):
    s = open(path, encoding='utf-8').read()
    s = re.sub(r'<style.*?</style>', '', s, flags=re.S)
    s = re.sub(r'<script.*?</script>', '', s, flags=re.S)
    s = re.sub(r'\{#.*?#\}', '', s, flags=re.S)
    out = []
    for m in TAG_TEXT.finditer(s):
        t = ' '.join(m.group(1).split())
        if t and not re.fullmatch(r'[\W\d_]*', t):
            out.append(t)
    out += [' '.join(m.group(1).split()) for m in ATTR.finditer(s)]
    return out


if __name__ == '__main__':
    for p in sys.argv[1:]:
        items = scan(p)
        print(f'== {p} ({len(items)})')
        for t in items:
            print('  ', t)
