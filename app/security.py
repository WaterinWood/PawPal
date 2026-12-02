"""Security plumbing: CSRF protection, secret key, cookie flags, headers, safe redirects
and a simple login throttle."""
import os
import secrets
import time
from collections import defaultdict, deque
from urllib.parse import urlparse

from flask import request, redirect, url_for, flash, jsonify, g
from flask_wtf.csrf import CSRFProtect, CSRFError

csrf = CSRFProtect()

PLACEHOLDER_KEYS = {'', 'your-secret-key-here', 'dev-key-change-in-production', 'change-me'}


def _secret_key(app):
    """Use SECRET_KEY from the environment, or a random key persisted in instance/ —
    never the well-known development default."""
    key = os.environ.get('SECRET_KEY', '')
    if key not in PLACEHOLDER_KEYS:
        return key
    path = os.path.join(app.instance_path, 'secret_key')
    os.makedirs(app.instance_path, exist_ok=True)
    try:
        # O_EXCL: if two processes start at once, only one creates the key; the other reads it.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            fh.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    with open(path, encoding='utf-8') as fh:
        key = fh.read().strip()
    if not key:                      # another process created the file but hasn't written yet
        import time
        time.sleep(0.2)
        with open(path, encoding='utf-8') as fh:
            key = fh.read().strip()
    return key


def init_security(app):
    app.config['SECRET_KEY'] = _secret_key(app)
    app.config.setdefault('SESSION_COOKIE_HTTPONLY', True)
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'          # Flask's default is None, so assign, don't setdefault
    app.config['REMEMBER_COOKIE_SAMESITE'] = 'Lax'
    app.config.setdefault('REMEMBER_COOKIE_HTTPONLY', True)
    if os.environ.get('HTTPS', '').lower() in ('1', 'true', 'yes') or \
            os.environ.get('PUBLIC_BASE_URL', '').startswith('https://'):
        app.config['SESSION_COOKIE_SECURE'] = True
        app.config['REMEMBER_COOKIE_SECURE'] = True
    app.config.setdefault('WTF_CSRF_TIME_LIMIT', None)   # token lives as long as the session
    csrf.init_app(app)

    @app.errorhandler(CSRFError)
    def _csrf_failed(e):
        msg = 'Your session expired or the form was out of date. Please try again.'
        if request.is_json or request.accept_mimetypes.best == 'application/json' or \
                request.headers.get('X-CSRFToken') is not None:
            return jsonify({'error': msg}), 400
        flash(msg, 'warning')
        return redirect(safe_back(url_for('care.today')))

    @app.before_request
    def _nonce():
        g.csp_nonce = secrets.token_urlsafe(16)

    @app.context_processor
    def _nonce_ctx():
        return {'csp_nonce': getattr(g, 'csp_nonce', '')}

    @app.after_request
    def _headers(resp):
        resp.headers.setdefault('X-Content-Type-Options', 'nosniff')
        resp.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        resp.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        resp.headers.setdefault('Permissions-Policy', 'geolocation=(self), camera=(self), microphone=()')
        # Scripts run only from PawPal itself, the two CDNs it uses (Bootstrap, Leaflet), or inline
        # blocks carrying this response's nonce. Injected <script> tags and inline event handlers
        # (onclick=...) are refused by the browser. Also: no plugins, no <base> hijacking, no framing
        # by other sites, and forms may only submit to PawPal itself.
        nonce = getattr(g, 'csp_nonce', None)
        script_src = "script-src 'self' https://cdn.jsdelivr.net https://unpkg.com" + (f" 'nonce-{nonce}'" if nonce else '')
        resp.headers.setdefault('Content-Security-Policy',
                                f"{script_src}; object-src 'none'; base-uri 'self'; frame-ancestors 'self'; form-action 'self'")
        return resp


def is_safe_path(target):
    """Only allow redirects to paths on this site (no scheme, no host, no '//' tricks)."""
    if not target:
        return False
    target = target.strip()
    parsed = urlparse(target)
    return (not parsed.scheme and not parsed.netloc and target.startswith('/')
            and not target.startswith('//') and '\\' not in target)


def safe_next(target, fallback):
    return target if is_safe_path(target) else fallback


def safe_back(fallback):
    """Redirect target from the Referer header, but only if it points at this site."""
    ref = request.referrer
    if ref:
        p = urlparse(ref)
        if p.netloc == request.host and p.scheme in ('http', 'https'):
            path = p.path + (('?' + p.query) if p.query else '')
            if is_safe_path(path):
                return path
    return fallback


class LoginThrottle:
    """Failed-login limits, stored in the database so every server worker sees the same counts.

    - 8 failures for one (IP, username) pair in 10 minutes blocks that pair;
    - 30 failures from one IP (any usernames) blocks that IP — stops password spraying.
    There is deliberately no per-username lock: otherwise anyone could lock a user out from anywhere.
    """

    def __init__(self, pair_limit=8, ip_limit=30, window=600):
        self.pair_limit, self.ip_limit, self.window = pair_limit, ip_limit, window

    @staticmethod
    def _keys(ip, username):
        ip = ip or '?'
        return f'pair:{ip}|{(username or "").strip().lower()}', f'ip:{ip}'

    def _count(self, key):
        from datetime import datetime, timedelta
        from app.models.care import LoginFailure
        since = datetime.utcnow() - timedelta(seconds=self.window)
        rows = LoginFailure.query.filter(LoginFailure.key == key, LoginFailure.created_at >= since) \
            .order_by(LoginFailure.created_at).all()
        return len(rows), (rows[0].created_at if rows else None)

    def blocked(self, ip, username):
        from datetime import datetime
        pair, ipk = self._keys(ip, username)
        for key, limit in ((pair, self.pair_limit), (ipk, self.ip_limit)):
            n, oldest = self._count(key)
            if n >= limit:
                return max(1, int(self.window - (datetime.utcnow() - oldest).total_seconds()))
        return 0

    def fail(self, ip, username):
        from datetime import datetime, timedelta
        from app import db
        from app.models.care import LoginFailure
        # keep the table bounded: anything older than the window is irrelevant
        LoginFailure.query.filter(LoginFailure.created_at < datetime.utcnow() - timedelta(seconds=self.window)).delete()
        for key in self._keys(ip, username):
            db.session.add(LoginFailure(key=key))
        db.session.commit()

    def reset(self, ip, username):
        from app import db
        from app.models.care import LoginFailure
        LoginFailure.query.filter_by(key=self._keys(ip, username)[0]).delete()
        db.session.commit()

    def clear(self):
        from app import db
        from app.models.care import LoginFailure
        LoginFailure.query.delete()
        db.session.commit()


login_throttle = LoginThrottle()
