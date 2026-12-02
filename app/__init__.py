from flask import Flask, redirect, url_for, session, request
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, current_user
from authlib.integrations.flask_client import OAuth
from flask_babel import Babel
import os

db = SQLAlchemy()
login_manager = LoginManager()
oauth = OAuth()
babel = Babel()

# Supported languages
LANGUAGES = {
    'en': 'English',
    'zh': '中文 (Chinese)'
}

def get_locale():
    """Select language based on user preference"""
    from flask import request, session, has_request_context
    
    if not has_request_context():
        return 'en'
    
    # Check if language is in session (user selected)
    if 'language' in session:
        lang = session['language']
        if lang in LANGUAGES:
            return lang
    
    # Use browser preference or default to English
    lang = request.accept_languages.best_match(list(LANGUAGES.keys())) or 'en'
    return lang

def create_app():
    app = Flask(__name__)
    
    # Config
    app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///petcare.db')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # uploads (photos) up to 16 MB
    app.config['LANGUAGES'] = LANGUAGES
    app.config['BABEL_DEFAULT_LOCALE'] = 'en'
    
    # Get absolute path to translations directory
    translation_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'translations')
    app.config['BABEL_TRANSLATION_DIRECTORIES'] = translation_dir
    
    # Behind a hosting provider's HTTPS proxy (Render, Fly, nginx…): trust X-Forwarded-* so
    # links, QR codes and secure cookies use the public https address.
    if os.environ.get('TRUST_PROXY', '').lower() in ('1', 'true', 'yes'):
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # Security: secret key, CSRF protection, cookie flags, headers
    from app.security import init_security
    init_security(app)

    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    from flask_babel import lazy_gettext
    login_manager.login_message = lazy_gettext('Please log in to access this page.')
    login_manager.login_message_category = 'info'
    oauth.init_app(app)
    babel.init_app(app, locale_selector=get_locale)

    # Jinja's "newstyle" gettext always applies %-formatting, which crashes on text such as
    # "90% of tasks". Use a gettext that only formats when values are actually passed.
    from flask_babel import gettext as _babel_gettext

    def _safe_gettext(string, **variables):
        return _babel_gettext(string, **variables) if string else string

    app.jinja_env.globals['_'] = _safe_gettext
    app.jinja_env.globals['gettext'] = _safe_gettext
    
    # Import User model first (needed for foreign keys)
    from app.models.user import User
    
    # Context processor for templates
    @app.context_processor
    def inject_conf():
        return dict(LANGUAGES=LANGUAGES, CURRENT_LANG=get_locale())
    
    # Register Google OAuth
    google = oauth.register(
        name='google',
        client_id=os.environ.get('GOOGLE_CLIENT_ID'),
        client_secret=os.environ.get('GOOGLE_CLIENT_SECRET'),
        server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
        client_kwargs={'scope': 'openid email profile'}
    )
    
    # Register Apple OAuth
    apple = oauth.register(
        name='apple',
        client_id=os.environ.get('APPLE_CLIENT_ID'),
        client_secret=os.environ.get('APPLE_CLIENT_SECRET'),
        server_metadata_url='https://appleid.apple.com/.well-known/openid-configuration',
        client_kwargs={'scope': 'openid email name'}
    )
    
    # Import models to register them with SQLAlchemy
    try:
        from app.models.pet import Pet
    except ImportError as e:
        print(f"Warning: Could not import some models: {e}")
    
    # Register blueprints
    from app.routes.auth import auth_bp
    from app.routes.pets import pets_bp
    from app.routes.health import health_bp
    from app.routes.appointments import appointments_bp
    from app.routes.social import social_bp
    from app.routes.diet import diet_bp
    from app.routes.services import services_bp
    from app.routes.activity import activity_bp
    from app.routes.reminder import reminder_bp
    from app.routes.health_monitor import health_monitor_bp
    from app.routes.advanced import advanced_bp
    from app.routes.care import care_bp
    from app.models import care as _care_models  # noqa: F401  (register tables)
    
    app.register_blueprint(auth_bp)
    app.register_blueprint(pets_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(appointments_bp)
    app.register_blueprint(social_bp)
    app.register_blueprint(diet_bp)
    app.register_blueprint(services_bp)
    app.register_blueprint(activity_bp)
    app.register_blueprint(reminder_bp)
    app.register_blueprint(health_monitor_bp)
    app.register_blueprint(advanced_bp)
    app.register_blueprint(care_bp)
    from app.routes.share import share_bp
    app.register_blueprint(share_bp)
    
    # Create tables
    with app.app_context():
        db.create_all()
        _add_missing_columns()
        _backfill_tokens()
    
    # Home route
    @app.route('/')
    def home():
        if current_user.is_authenticated:
            return redirect(url_for('care.today'))
        return redirect(url_for('auth.login'))
    
    @app.cli.command('seed-demo')
    def seed_demo_cmd():
        """Create (or refresh) the demo account with sample pets."""
        from app.services.demo import get_or_create_demo_user, seed_demo
        user = get_or_create_demo_user()
        seed_demo(user)
        print('Demo data ready. Open /demo in the browser to log in as the demo user.')

    @app.cli.command('signals-report')
    def signals_report_cmd():
        """How often alerts fire and what owners said happened afterwards."""
        from app.services.baseline import report
        print('\n'.join(report()))

    return app


def _backfill_tokens():
    """Pets created before PawPal (or before a token column existed) get their passport/sitter tokens."""
    from app.models.pet import Pet
    changed = False
    for pet in Pet.query.filter((Pet.share_token == None) | (Pet.sitter_token == None)).all():  # noqa: E711
        pet.ensure_token()
        pet.ensure_sitter_token()
        changed = True
    if changed:
        db.session.commit()


def _add_missing_columns():
    """Tiny migration helper: SQLite's create_all() never adds columns to existing
    tables, so add any model columns that are missing (all new columns are nullable)."""
    from sqlalchemy import inspect, text
    insp = inspect(db.engine)
    existing_tables = set(insp.get_table_names())
    with db.engine.begin() as conn:
        for table in db.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            have = {c['name'] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                coltype = col.type.compile(dialect=db.engine.dialect)
                conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {coltype}'))
                if col.unique or col.index:
                    conn.execute(text(f'CREATE {"UNIQUE " if col.unique else ""}INDEX IF NOT EXISTS '
                                      f'ix_{table.name}_{col.name} ON {table.name} ({col.name})'))
