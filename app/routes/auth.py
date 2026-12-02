from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_user, logout_user, current_user
from app import db, login_manager, oauth
from app.models.user import User

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        password_confirm = request.form.get('password_confirm')
        
        if not username or not email or not password:
            flash('All fields are required!', 'error')
            return redirect(url_for('auth.register'))
        
        if password != password_confirm:
            flash('Passwords do not match!', 'error')
            return redirect(url_for('auth.register'))
        
        from app.services.demo import is_reserved_username
        if (email or '').strip().lower().endswith('@pawpal.example'):
            flash('That email address is reserved. Please use your own email.', 'error')
            return redirect(url_for('auth.register'))
        if is_reserved_username(username):
            flash('That username is reserved. Please choose another.', 'error')
            return redirect(url_for('auth.register'))

        if User.query.filter_by(username=username).first():
            flash('Username already exists!', 'error')
            return redirect(url_for('auth.register'))
        
        if User.query.filter_by(email=email).first():
            flash('Email already exists!', 'error')
            return redirect(url_for('auth.register'))
        
        user = User(username=username, email=email)
        user.set_password(password)
        
        db.session.add(user)
        db.session.commit()
        
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('auth.login'))
    
    return render_template('auth/register.html')

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''
        from app.security import login_throttle
        keys = (request.remote_addr, username)
        wait = login_throttle.blocked(*keys)
        if wait:
            flash(f'Too many failed attempts. Please wait {max(1, wait // 60)} minute(s) and try again.', 'error')
            return render_template('auth/login.html'), 429
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.password_hash and user.check_password(password):
            login_throttle.reset(*keys)
            login_user(user)
            flash(f'Welcome back, {user.username}!', 'success')
            return redirect(url_for('care.today'))
        else:
            login_throttle.fail(*keys)
            flash('Invalid username or password!', 'error')
    
    return render_template('auth/login.html')

@auth_bp.route('/logout', methods=['POST'])
def logout():
    logout_user()
    flash('You have been logged out.', 'success')
    return redirect(url_for('auth.login'))

@auth_bp.route('/google')
def google_login():
    """Redirect to Google for authentication"""
    redirect_uri = url_for('auth.google_callback', _external=True)
    return oauth.google.authorize_redirect(redirect_uri)

@auth_bp.route('/google/callback')
def google_callback():
    """Handle Google OAuth callback"""
    try:
        token = oauth.google.authorize_access_token()
        user_info = token.get('userinfo')
        
        if not user_info:
            flash('Failed to get user information from Google', 'error')
            return redirect(url_for('auth.login'))
        
        google_id = user_info.get('sub')
        email = user_info.get('email')
        name = user_info.get('name', email.split('@')[0])
        
        # Check if user already exists with Google ID
        user = User.query.filter_by(google_id=google_id).first()
        
        if user:
            login_user(user)
            flash(f'Welcome back, {user.username}!', 'success')
            return redirect(url_for('care.today'))
        
        # Check if email already exists
        user = User.query.filter_by(email=email).first()
        
        if user:
            # Link Google account to existing user
            user.google_id = google_id
            db.session.commit()
            login_user(user)
            flash('Google account linked successfully!', 'success')
            return redirect(url_for('care.today'))
        
        # Create new user with Google OAuth
        username = name.replace(' ', '_').lower()
        
        # Ensure unique username
        counter = 1
        original_username = username
        while User.query.filter_by(username=username).first():
            username = f"{original_username}{counter}"
            counter += 1
        
        user = User(username=username, email=email, google_id=google_id)
        db.session.add(user)
        db.session.commit()
        
        login_user(user)
        flash(f'Welcome, {user.username}! Your account has been created.', 'success')
        return redirect(url_for('care.today'))
    
    except Exception as e:
        flash('Authentication with Google failed!', 'error')
        print(f"Google OAuth error: {str(e)}")
        return redirect(url_for('auth.login'))

@auth_bp.route('/apple')
def apple_login():
    """Redirect to Apple for authentication"""
    redirect_uri = url_for('auth.apple_callback', _external=True)
    return oauth.apple.authorize_redirect(redirect_uri)

@auth_bp.route('/apple/callback')
def apple_callback():
    """Handle Apple OAuth callback"""
    try:
        token = oauth.apple.authorize_access_token()
        user_info = token.get('userinfo')
        
        if not user_info:
            # Try to get from ID token claims
            id_token = token.get('id_token')
            if id_token:
                from authlib.jose import jwt
                claims = jwt.decode(id_token, options={"verify_signature": False})
                user_info = claims
            else:
                flash('Failed to get user information from Apple', 'error')
                return redirect(url_for('auth.login'))
        
        apple_id = user_info.get('sub')
        email = user_info.get('email') or session.get('apple_email', '')
        
        if not email or not apple_id:
            flash('Could not retrieve email from Apple ID. Please try again.', 'error')
            return redirect(url_for('auth.login'))
        
        # Check if user already exists with Apple ID
        user = User.query.filter_by(apple_id=apple_id).first()
        
        if user:
            login_user(user)
            flash(f'Welcome back, {user.username}!', 'success')
            return redirect(url_for('care.today'))
        
        # Check if email already exists
        user = User.query.filter_by(email=email).first()
        
        if user:
            # Link Apple account to existing user
            user.apple_id = apple_id
            db.session.commit()
            login_user(user)
            flash('Apple ID linked successfully!', 'success')
            return redirect(url_for('care.today'))
        
        # Create new user with Apple OAuth
        # Extract name from email if full name not available
        name = user_info.get('name', {})
        if isinstance(name, dict):
            first_name = name.get('firstName', '')
            last_name = name.get('lastName', '')
            full_name = f"{first_name} {last_name}".strip()
        else:
            full_name = email.split('@')[0]
        
        username = full_name.replace(' ', '_').lower() if full_name else email.split('@')[0]
        
        # Ensure unique username
        counter = 1
        original_username = username
        while User.query.filter_by(username=username).first():
            username = f"{original_username}{counter}"
            counter += 1
        
        user = User(username=username, email=email, apple_id=apple_id)
        db.session.add(user)
        db.session.commit()
        
        login_user(user)
        flash(f'Welcome, {user.username}! Your account has been created with Apple ID.', 'success')
        return redirect(url_for('care.today'))
    
    except Exception as e:
        flash('Authentication with Apple failed!', 'error')
        print(f"Apple OAuth error: {str(e)}")
        return redirect(url_for('auth.login'))

@auth_bp.route('/set-language/<language>')
def set_language(language):
    """Set user's preferred language"""
    from app import LANGUAGES
    
    if language in LANGUAGES:
        session['language'] = language
    
    # Redirect to the previous page or home
    from app.security import safe_back
    return redirect(safe_back(url_for('care.today')))
