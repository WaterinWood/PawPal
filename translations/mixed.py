"""Show template lines that still contain bare English words outside {{ }}, {% %} and tags."""
import re
import sys
for p in sys.argv[1:]:
    s = open(p, encoding='utf-8').read()
    s_noscript = re.sub(r'<script.*?</script>|<style.*?</style>', lambda m: '\n' * m.group(0).count('\n'), s, flags=re.S)
    for n, line in enumerate(s_noscript.split('\n'), 1):
        t = re.sub(r'\{\{.*?\}\}|\{%.*?%\}|\{#.*?#\}', ' ', line)
        t = re.sub(r'<[^>]*>', ' ', t)
        words = re.findall(r"[A-Za-z][A-Za-z']{2,}", t)
        words = [w for w in words if w not in ('PawPal', 'localhost', 'FVRCP', 'DHPP', 'RHDV2', 'FeLV', 'LOST', 'PUBLIC_BASE_URL', 'kcal')]
        if words:
            print(f'{p}:{n}: {line.strip()[:170]}')
