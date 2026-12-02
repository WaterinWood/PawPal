"""Social sharing: public post pages, share cards (PNG) for Instagram & co."""
import os
import secrets

from flask import Blueprint, render_template, request, jsonify, abort, Response, url_for, current_app
from flask_login import login_required, current_user

from app import db
from app.models.pet import Pet
from app.models.social import Post
from app.services import share_cards
from app.routes.care import _public_url, _pet_by_token
from app import get_locale
from flask_babel import gettext as _t
from app.timeutil import local_today, local_now  # noqa: F401

share_bp = Blueprint('share', __name__)

UPLOADS = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static', 'uploads')


def _pet_photo(pet):
    return os.path.join(UPLOADS, 'pets', pet.photo_filename) if pet and pet.photo_filename else None


def _shared_pet(post):
    """The pet shown with a public post — only if it belongs to the post's author."""
    pet = post.pet
    return pet if pet is not None and pet.owner_id == post.user_id else None


def _post_links(post):
    return {
        'url': _public_url('share.public_post', token=post.share_token),
        'square': _public_url('share.post_card', token=post.share_token, fmt='square'),
        'story': _public_url('share.post_card', token=post.share_token, fmt='story'),
        'title': f'{_shared_pet(post).name if _shared_pet(post) else post.author.username} · PawPal',
        'text': (post.content[:180] + ('…' if len(post.content) > 180 else '')),
        'filename': f'pawpal-{(_shared_pet(post).name if _shared_pet(post) else "post").lower()}',
    }


_CARD_CACHE = {}
_CARD_CACHE_MAX = 128


def _cached(key, render_fn):
    """Tiny in-process cache: cards are re-drawn only when the pet/post changes."""
    data = _CARD_CACHE.get(key)
    if data is None:
        data = render_fn()
        if len(_CARD_CACHE) >= _CARD_CACHE_MAX:
            _CARD_CACHE.pop(next(iter(_CARD_CACHE)))
        _CARD_CACHE[key] = data
    return data


def _png(data, name):
    from urllib.parse import quote
    resp = Response(data, mimetype='image/png')
    # Bearer-link content: don't let browsers or shared caches keep it after a link is revoked.
    resp.headers['Cache-Control'] = 'no-store'
    if request.args.get('download'):
        # ASCII fallback + RFC 6266 UTF-8 name, so Chinese pet names don't break the header
        ascii_name = ''.join(ch if ch.isascii() and (ch.isalnum() or ch in '-_') else '-' for ch in name).strip('-') or 'pawpal'
        resp.headers['Content-Disposition'] = (f'attachment; filename="{ascii_name}.png"; '
                                               f"filename*=UTF-8''{quote(name + '.png')}")
    return resp


# ---------------------------------------------------------------- Community posts

@share_bp.route('/social/<int:post_id>/share', methods=['POST'])
@login_required
def share_post(post_id):
    post = Post.query.get_or_404(post_id)
    if post.user_id != current_user.id:
        if not post.share_token:
            abort(403)          # only the author can make a post public
        return jsonify(_post_links(post))
    if not post.share_token:
        post.share_token = secrets.token_urlsafe(9)
        db.session.commit()
    data = _post_links(post)
    data['owner'] = True
    data['unshare'] = url_for('share.unshare_post', post_id=post.id)
    return jsonify(data)


@share_bp.route('/social/<int:post_id>/unshare', methods=['POST'])
@login_required
def unshare_post(post_id):
    post = Post.query.get_or_404(post_id)
    if post.user_id != current_user.id:
        abort(403)
    post.share_token = None
    db.session.commit()
    return jsonify({'ok': True})


@share_bp.route('/c/<token>')
def public_post(token):
    post = Post.query.filter_by(share_token=token).first_or_404() if token else abort(404)
    return render_template('share/public_post.html', post=post, pet=_shared_pet(post), links=_post_links(post))


@share_bp.route('/c/<token>/card.png')
def post_card(token):
    post = Post.query.filter_by(share_token=token).first_or_404() if token else abort(404)
    fmt = 'story' if request.args.get('fmt') == 'story' else 'square'
    pet = _shared_pet(post)
    photo = os.path.join(UPLOADS, 'posts', post.image_filename) if post.image_filename else _pet_photo(pet)
    sub = ' · '.join(x for x in ((pet.breed or _t(pet.species)) if pet else None,
                                 f'@{post.author.username}') if x)
    key = ('post', token, fmt, str(post.updated_at), str(pet.updated_at if pet else ''), get_locale())
    png = _cached(key, lambda: share_cards.render(
        fmt=fmt, accent=pet.accent if pet else '#0f766e', photo_path=photo,
        kicker=_t('From the PawPal community'), title=pet.name if pet else post.author.username,
        letter=pet.name if pet else post.author.username, subtitle=sub, body=post.content,
        footer=post.created_at.strftime('%d %b %Y'), url=_public_url('share.public_post', token=token),
        scan_label=_t('Scan for details')))
    return _png(png, f'pawpal-post-{fmt}')


# ---------------------------------------------------------------- Passport & LOST poster cards

@share_bp.route('/p/<token>/card.png')
def passport_card(token):
    pet = _pet_by_token(token)
    fmt = 'story' if request.args.get('fmt') == 'story' else 'square'
    url = _public_url('care.passport', token=pet.share_token)
    key = ('pet', token, fmt, str(pet.updated_at), bool(pet.lost_mode), get_locale())

    def draw():
        if pet.lost_mode:
            lines = []
            if pet.lost_area:
                lines.append(_t('Last seen near %(place)s', place=pet.lost_area))
            lines.append(' · '.join(x for x in (pet.breed or _t(pet.species), pet.color_markings) if x))
            if pet.lost_note:
                lines.append(pet.lost_note)
            return share_cards.render(
                fmt=fmt, lost=True, accent=pet.accent, photo_path=_pet_photo(pet), kicker=_t('Lost pet - please share'),
                letter=pet.name, title=_t('LOST %(species)s', species=_t(pet.species).upper()), subtitle=pet.name,
                body='\n'.join(lines),
                cta=_t('Call %(phone)s', phone=pet.emergency_phone) if pet.emergency_phone else _t('See details'),
                footer=_t('Missing since %(date)s', date=pet.lost_since.strftime('%d %b')) if pet.lost_since else '',
                url=url, show_qr=True, scan_label=_t('Scan for details'))
        bits = [x for x in (pet.age_label, _t(pet.sex) if pet.sex else None, pet.temperament) if x]
        return share_cards.render(
            fmt=fmt, accent=pet.accent, photo_path=_pet_photo(pet), kicker=_t('Pet passport'), title=pet.name, letter=pet.name,
            subtitle=' · '.join(x for x in (pet.breed, _t(pet.species)) if x),
            body=' · '.join(bits) or _t('Meet %(name)s!', name=pet.name), footer=_t('Scan for care info'), url=url,
            show_qr=True, scan_label=_t('Scan for details'))

    png = _cached(key, draw)
    return _png(png, f'{pet.name.lower()}-{"lost" if pet.lost_mode else "passport"}-{fmt}')
