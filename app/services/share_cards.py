"""Render shareable PNG cards (Instagram story 1080×1920 or square 1080×1080) with Pillow.

Used for community posts, pet passports and LOST posters. Instagram has no web
"share link" API, so a ready-made image is the practical way to post there.
"""
import contextvars
import io
import os
import re

import segno
from PIL import Image, ImageDraw, ImageFont, ImageOps

_FONT_CANDIDATES = {
    'bold': [
        '/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf',
        '/System/Library/Fonts/Supplemental/Arial Bold.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
        '/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf',
        'C:/Windows/Fonts/arialbd.ttf',
    ],
    'regular': [
        '/System/Library/Fonts/Supplemental/Arial.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
        '/usr/share/fonts/dejavu/DejaVuSans.ttf',
        'C:/Windows/Fonts/arial.ttf',
    ],
}
# Fonts that can draw Chinese (and Latin). Docker installs fonts-noto-cjk.
_CJK_CANDIDATES = {
    'bold': [
        '/System/Library/Fonts/STHeiti Medium.ttc',
        '/System/Library/Fonts/Hiragino Sans GB.ttc',
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',
        '/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc',
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
        'C:/Windows/Fonts/msyhbd.ttc',
        '/System/Library/Fonts/Supplemental/Arial Unicode.ttf',
    ],
    'regular': [
        '/System/Library/Fonts/STHeiti Light.ttc',
        '/System/Library/Fonts/Hiragino Sans GB.ttc',
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
        '/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc',
        'C:/Windows/Fonts/msyh.ttc',
        '/System/Library/Fonts/Supplemental/Arial Unicode.ttf',
    ],
}
_font_cache = {}
_cjk_mode = contextvars.ContextVar('pawpal_cjk_mode', default=False)
_CJK_CHAR = re.compile('[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef\u3000-\u303f]')


def has_cjk(text):
    return bool(_CJK_CHAR.search(text or ''))

# Emoji and pictographs can't be drawn reliably with standard fonts, so strip them.
_EMOJI = re.compile('[\U00010000-\U0010FFFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u20E3]')


def font(size, weight='regular', text=None):
    """A TrueType font; a CJK-capable one if `text` (or the card being drawn) contains Chinese."""
    cjk = has_cjk(text) if text is not None else _cjk_mode.get()
    key = (size, weight, cjk)
    if key not in _font_cache:
        f = None
        candidates = (_CJK_CANDIDATES[weight] if cjk else []) + _FONT_CANDIDATES[weight]
        for path in candidates:
            if os.path.exists(path):
                try:
                    f = ImageFont.truetype(path, size)
                    break
                except OSError:
                    continue
        if f is None:
            try:
                f = ImageFont.load_default(size=size)     # Pillow >= 10.1
            except TypeError:
                f = ImageFont.load_default()
        _font_cache[key] = f
    return _font_cache[key]


def _size(fnt, fallback):
    return getattr(fnt, 'size', fallback)


def clean(text):
    text = _EMOJI.sub('', text or '')
    if not _cjk_mode.get():          # Latin fonts used here may lack the middle dot
        text = text.replace('\u00b7', '-')
    return re.sub(r'[ \t]+', ' ', text).strip()


def _hex(c):
    c = c.lstrip('#')
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


_TOKEN = re.compile('[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef\u3000-\u303f]|[^\\s\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef\u3000-\u303f]+')


def _join(a, b):
    """Join two tokens: no space next to a CJK character, a space between Latin words."""
    if not a:
        return b
    return a + b if has_cjk(a[-1]) or has_cjk(b[0]) else a + ' ' + b


def _ellipsize(draw, text, fnt, max_w):
    if draw.textlength(text, font=fnt) <= max_w:
        return text
    while text and draw.textlength(text + '…', font=fnt) > max_w:
        text = text[:-1]
    return text.rstrip() + '…'


def wrap(draw, text, fnt, max_w, max_lines):
    """Wrap to at most `max_lines` lines of width `max_w`; Chinese wraps per character."""
    tokens = _TOKEN.findall(clean(text))
    lines, line, used = [], '', 0
    for i, tok in enumerate(tokens):
        trial = _join(line, tok)
        if draw.textlength(trial, font=fnt) <= max_w:
            line = trial
            used = i + 1
            continue
        if line:
            lines.append(line)
            if len(lines) == max_lines:
                break
        line = _ellipsize(draw, tok, fnt, max_w) if draw.textlength(tok, font=fnt) > max_w else tok
        used = i + 1
    else:
        if line:
            lines.append(line)
    lines = lines[:max_lines]
    if lines and used < len(tokens) or (lines and len(lines) == max_lines and used < len(tokens)):
        lines[-1] = _ellipsize(draw, lines[-1] + ' …', fnt, max_w) if not lines[-1].endswith('…') else lines[-1]
    return lines


def fit_text(draw, text, weight, size, max_w, min_size=24):
    """Largest font (<= size, >= min_size) at which `text` fits; if it still doesn't, cut it with '…'."""
    text = clean(text)
    fnt = font(size, weight)
    while size > min_size and draw.textlength(text, font=fnt) > max_w:
        size -= 4
        fnt = font(size, weight)
    return _ellipsize(draw, text, fnt, max_w), fnt


def _photo(path, size, radius, fallback_letter, accent):
    """A rounded-square photo, or a letter tile if there's no photo."""
    mask = Image.new('L', (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size, size), radius=radius, fill=255)
    if path and os.path.exists(path):
        try:
            img = ImageOps.fit(Image.open(path).convert('RGB'), (size, size), Image.LANCZOS)
            out = Image.new('RGBA', (size, size))
            out.paste(img, (0, 0), mask)
            return out
        except Exception:
            pass
    tile = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile)
    d.rounded_rectangle((0, 0, size, size), radius=radius, fill=_mix(accent, (255, 255, 255), .25))
    f = font(int(size * .52), 'bold')
    letter = (clean(fallback_letter) or '?')[0].upper()
    d.text((size / 2, size / 2), letter, font=f, fill='white', anchor='mm')
    return tile


def _paws(draw, x, y, s, fill):
    """A little paw print drawn with circles."""
    draw.ellipse((x - s * .55, y - s * .25, x + s * .55, y + s * .6), fill=fill)
    for dx, dy in ((-.6, -.55), (-.2, -.85), (.2, -.85), (.6, -.55)):
        r = s * .22
        draw.ellipse((x + dx * s - r, y + dy * s - r, x + dx * s + r, y + dy * s + r), fill=fill)


def _qr(url, size):
    buf = io.BytesIO()
    segno.make(url, error='m').save(buf, kind='png', scale=10, border=1, dark='#1c2530')
    buf.seek(0)
    return Image.open(buf).convert('RGB').resize((size, size), Image.NEAREST)


def render(*, fmt='square', accent='#0f766e', photo_path=None, kicker='', title='', subtitle='',
           body='', footer='', url='', lost=False, cta='', show_qr=False, letter=None, scan_label='Scan for details'):
    token = _cjk_mode.set(any(has_cjk(t) for t in (kicker, title, subtitle, body, footer, cta, letter or '')))
    try:
        return _render(fmt=fmt, accent=accent, photo_path=photo_path, kicker=kicker, title=title, subtitle=subtitle,
                       body=body, footer=footer, url=url, lost=lost, cta=cta, show_qr=show_qr, letter=letter,
                       scan_label=scan_label)
    finally:
        _cjk_mode.reset(token)


def _render(*, fmt, accent, photo_path, kicker, title, subtitle, body, footer, url, lost, cta, show_qr, letter,
            scan_label):
    W, H = (1080, 1920) if fmt == 'story' else (1080, 1080)
    story = fmt == 'story'
    base = _hex('#b91c1c') if lost else _hex(accent)
    ink, muted = (28, 37, 48), (107, 114, 128)
    img = Image.new('RGB', (W, H), base)
    d = ImageDraw.Draw(img)

    # gradient + decorative paws
    for i in range(H):
        d.line([(0, i), (W, i)], fill=_mix(base, _mix(base, (0, 0, 0), .25), i / H))
    paw = _mix(base, (255, 255, 255), .12)
    for (px, py, ps) in ((W - 120, 120, 60), (W - 230, 230, 40), (110, H - 140, 50)):
        _paws(d, px, py, ps, paw)

    pad = 70
    y = 150 if story else 90
    if kicker:
        k_txt, k_font = fit_text(d, clean(kicker).upper(), 'bold', 40 if story else 34, W - 2 * pad - 140)
        d.text((pad, y), k_txt, font=k_font, fill=_mix(base, (255, 255, 255), .7))
        y += 70 if story else 60
    if lost:
        t_txt, big = fit_text(d, title, 'bold', 190 if story else 150, W - 2 * pad, min_size=60)
        d.text((pad, y - 10), t_txt, font=big, fill='white')
        y += _size(big, 150) + (25 if story else 15)

    card_top = y + (20 if story else 0)
    card = (pad - 20, card_top, W - pad + 20, H - (170 if story else 110))
    d.rounded_rectangle(card, radius=48, fill='white')
    inner_l, inner_r = card[0] + 40, card[2] - 40

    # photo
    ph = 440 if story else 300
    if lost:
        ph = 380 if story else 230
    px = W // 2 - ph // 2 if story else inner_l
    py = card_top + 40
    photo = _photo(photo_path, ph, 70, letter or (subtitle if lost else title), _hex(accent))
    img.paste(photo, (px, py), photo)
    d = ImageDraw.Draw(img)
    name = clean(subtitle if lost else title)

    # reserve space at the bottom of the card for QR and call-to-action
    bottom = card[3] - 40
    text_limit = bottom
    q = 230 if story else 190
    if show_qr and url:
        qr = _qr(url, q)
        if story:
            qy = bottom - q
            img.paste(qr, (W // 2 - q // 2, qy))
            d = ImageDraw.Draw(img)
            d.text((W // 2, qy - 14), clean(scan_label), font=font(32, 'bold'), fill=muted, anchor='md')
            text_limit = qy - 70
        else:
            qx, qy = inner_r - q, bottom - q
            img.paste(qr, (qx, qy))
            d = ImageDraw.Draw(img)
            d.text((qx - 24, qy + q - 46), clean(scan_label), font=font(28, 'bold'), fill=muted, anchor='ra')
            short = url.replace('https://', '').replace('http://', '')
            d.text((qx - 24, qy + q - 10), short if len(short) <= 40 else short[:39] + '…',
                   font=font(22), fill=muted, anchor='ra')
            text_limit = qy - 20
    if cta:
        c_txt, cf = fit_text(d, cta, 'bold', 52 if story else 44, inner_r - inner_l - 80 - (0 if story else 0))
        cw = d.textlength(c_txt, font=cf) + 80
        bx0 = W // 2 - cw / 2 if story else inner_l
        by1 = text_limit
        d.rounded_rectangle((bx0, by1 - 100, bx0 + cw, by1), radius=50, fill=base)
        d.text((bx0 + cw / 2, by1 - 50), c_txt, font=cf, fill='white', anchor='mm')
        text_limit = by1 - 130

    # name + meta
    if story:
        n_txt, nf = fit_text(d, name, 'bold', 84, inner_r - inner_l, min_size=40)
        ty = py + ph + 36
        d.text((W // 2, ty), n_txt, font=nf, fill=ink, anchor='ma')
        ty += _size(nf, 84) + 24
        if subtitle and not lost:
            s_txt, s_font = fit_text(d, subtitle, 'regular', 40, inner_r - inner_l)
            d.text((W // 2, ty), s_txt, font=s_font, fill=muted, anchor='ma')
            ty += 70
        tx, tw, center = W // 2, inner_r - inner_l, True
    else:
        tx0 = px + ph + 40
        n_txt, nf = fit_text(d, name, 'bold', 68, inner_r - tx0, min_size=36)
        d.text((tx0, py + 20), n_txt, font=nf, fill=ink)
        meta = clean(subtitle) if not lost else ''
        my = py + 30 + _size(nf, 68) + 16
        if meta:
            for l in wrap(d, meta, font(34), inner_r - tx0, 3):
                d.text((tx0, my), l, font=font(34), fill=muted)
                my += 44
        if lost:   # square LOST card: details go beside the photo, leaving room for the call button
            lines_left = max(1, (text_limit - 20 - my) // 38)
            for para in [p for p in (clean(x) for x in (body or '').split('\n')) if p]:
                for l in wrap(d, para, font(30), inner_r - tx0, lines_left):
                    d.text((tx0, my), l, font=font(30), fill=ink)
                    my += 38
                    lines_left -= 1
                my += 8
                if lines_left <= 0:
                    break
            body = ''
        ty = py + ph + 36
        tx, tw, center = inner_l, inner_r - inner_l, False

    # body paragraphs, shrinking to fit the space left
    paras = [p for p in (clean(x) for x in (body or '').split('\n')) if p]
    for size in ((48, 44, 40, 36, 32) if story else (46, 42, 38, 34, 30)):
        f = font(size)
        lh = int(size * 1.32)
        avail = max(1, (text_limit - ty) // lh)
        laid, used = [], 0
        for i, p in enumerate(paras):
            room = avail - used - (1 if laid else 0)
            if room <= 0:
                break
            ls = wrap(d, p, f, tw, room)
            if laid:
                laid.append('')
                used += 1
            laid += ls
            used += len(ls)
        total = sum(len(wrap(d, p, f, tw, 99)) for p in paras) + max(0, len(paras) - 1)
        if used >= total or size in (32, 30):
            break
    for i, l in enumerate(laid):
        if not l:
            continue
        yy = ty + i * lh
        if center:
            d.text((tx, yy), l, font=f, fill=ink, anchor='ma')
        else:
            d.text((tx, yy), l, font=f, fill=ink)

    # footer
    fy = H - (110 if story else 70)
    _paws(d, pad + 16, fy + 6, 20, 'white')
    d.text((pad + 50, fy - 10), 'PawPal', font=font(40, 'bold'), fill='white')
    if footer:
        d.text((W - pad, fy - 4), clean(footer), font=font(30), fill=_mix(base, (255, 255, 255), .8), anchor='ra')

    out = io.BytesIO()
    img.save(out, 'PNG', optimize=True)
    return out.getvalue()
