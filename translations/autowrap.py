"""Wrap untranslated visible template text in {{ _('…') }} (developer helper, run once per template).

- whole text nodes between tags and placeholder/title/aria-label/alt attributes;
- <option>Text</option> without a value gets value="Text" first, so the submitted value stays English;
- skips <script>/<style>, Jinja expressions, and words in SKIP.
"""
import re
import sys

SKIP = {'PawPal', 'localhost', 'PUBLIC_BASE_URL', 'FVRCP', 'FeLV', 'RHDV2', 'DHPP', 'LOST', 'kg'}
SKIP_RE = re.compile(r"^[\W\d_]*$|' ~ |\{|\}")


def _q(t):
    return t.replace('\\', '\\\\').replace("'", "\\'")


def wrap_text(segment):
    def opt(m):
        attrs, text = m.group(1), m.group(2)
        t = text.strip()
        if not t or SKIP_RE.search(t) or t in SKIP or '{{' in text:
            return m.group(0)
        if 'value=' not in attrs:
            attrs = f'{attrs} value="{t}"'
        return f"<option{attrs}>{{{{ _('{_q(t)}') }}}}</option>"
    segment = re.sub(r'<option([^>]*)>([^<]*)</option>', opt, segment)

    def node(m):
        raw = m.group(1)
        t = ' '.join(raw.split())
        if not t or SKIP_RE.search(t) or t in SKIP or not re.search('[A-Za-z]', t) or '_(' in raw:
            return m.group(0)
        lead = raw[:len(raw) - len(raw.lstrip())]
        trail = raw[len(raw.rstrip()):]
        return f">{lead}{{{{ _('{_q(t)}') }}}}{trail}<"
    segment = re.sub(r'>([^<>]+)<', node, segment)

    def attr(m):
        name, val = m.group(1), m.group(2)
        t = ' '.join(val.split())
        if not t or SKIP_RE.search(t) or t in SKIP or not re.search('[A-Za-z]', t):
            return m.group(0)
        return f'{name}="{{{{ _(\'{_q(t)}\') }}}}"'
    segment = re.sub(r'\b(placeholder|title|aria-label|alt)="([^"{}]*)"', attr, segment)
    return segment


def process(path):
    s = open(path, encoding='utf-8').read()
    parts = re.split(r'(<script.*?</script>|<style.*?</style>|\{#.*?#\}|\{%.*?%\}|\{\{.*?\}\})', s, flags=re.S)
    out = []
    for i, part in enumerate(parts):
        out.append(part if i % 2 else wrap_text(part))
    new = ''.join(out)
    open(path, 'w', encoding='utf-8').write(new)
    return new.count("{{ _('") - s.count("{{ _('")


if __name__ == '__main__':
    for p in sys.argv[1:]:
        print(p, process(p))
