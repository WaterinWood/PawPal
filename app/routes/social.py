from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app import db
from app.models.social import Post, Comment, Like
from app.models.pet import Pet
from app.models.user import User
from datetime import datetime
import os
from werkzeug.utils import secure_filename
from PIL import Image

social_bp = Blueprint('social', __name__, url_prefix='/social')

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'app', 'static', 'uploads', 'posts')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def save_post_image(file, post_id):
    """Save and optimize post image"""
    if file and allowed_file(file.filename):
        file.seek(0, os.SEEK_END)
        file_size = file.tell()
        file.seek(0)
        
        if file_size > MAX_FILE_SIZE:
            flash(f'File too large. Maximum size is {MAX_FILE_SIZE / 1024 / 1024}MB', 'error')
            return None
        
        filename = secure_filename(f"post_{post_id}_{int(datetime.now().timestamp())}.jpg")
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        
        try:
            img = Image.open(file)
            img.thumbnail((1000, 1000))
            img.save(filepath, 'JPEG', quality=85)
            return filename
        except Exception as e:
            flash(f'Error uploading image: {str(e)}', 'error')
            return None
    
    return None

@social_bp.route('/feed')
@login_required
def feed():
    page = request.args.get('page', 1, type=int)
    posts = Post.query.order_by(Post.created_at.desc()).paginate(page=page, per_page=10)
    return render_template('social/feed.html', posts=posts)

@social_bp.route('/create', methods=['GET', 'POST'])
@login_required
def create_post():
    if request.method == 'POST':
        content = request.form.get('content')
        pet_id = request.form.get('pet_id')
        
        if not content or not content.strip():
            flash('Post content cannot be empty!', 'error')
            return redirect(url_for('social.create_post'))
        
        # only the author's own pets can be attached to a post
        own_pet = Pet.query.filter_by(id=int(pet_id), owner_id=current_user.id).first() if (pet_id or '').isdigit() else None
        post = Post(
            user_id=current_user.id,
            pet_id=own_pet.id if own_pet else None,
            content=content
        )
        
        db.session.add(post)
        db.session.flush()
        
        # Handle image upload
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename:
                image_filename = save_post_image(file, post.id)
                if image_filename:
                    post.image_filename = image_filename
        
        db.session.commit()
        flash('Post shared successfully!', 'success')
        return redirect(url_for('social.feed'))
    
    pets = Pet.query.filter_by(owner_id=current_user.id).all()
    return render_template('social/create_post.html', pets=pets)

@social_bp.route('/<int:post_id>')
@login_required
def view_post(post_id):
    post = Post.query.get_or_404(post_id)
    return render_template('social/view_post.html', post=post)

@social_bp.route('/<int:post_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_post(post_id):
    post = Post.query.get_or_404(post_id)
    
    if post.user_id != current_user.id:
        flash('You can only edit your own posts!', 'error')
        return redirect(url_for('social.feed'))
    
    if request.method == 'POST':
        post.content = request.form.get('content')
        
        if not post.content or not post.content.strip():
            flash('Post content cannot be empty!', 'error')
            return redirect(url_for('social.edit_post', post_id=post_id))
        
        # Handle image upload
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename:
                # Delete old image if exists
                if post.image_filename:
                    old_filepath = os.path.join(UPLOAD_FOLDER, post.image_filename)
                    if os.path.exists(old_filepath):
                        os.remove(old_filepath)
                
                image_filename = save_post_image(file, post.id)
                if image_filename:
                    post.image_filename = image_filename
        
        db.session.commit()
        flash('Post updated successfully!', 'success')
        return redirect(url_for('social.view_post', post_id=post_id))
    
    pets = Pet.query.filter_by(owner_id=current_user.id).all()
    return render_template('social/edit_post.html', post=post, pets=pets)

@social_bp.route('/<int:post_id>/delete', methods=['POST'])
@login_required
def delete_post(post_id):
    post = Post.query.get_or_404(post_id)
    
    if post.user_id != current_user.id:
        flash('You can only delete your own posts!', 'error')
        return redirect(url_for('social.feed'))
    
    # Delete image if exists
    if post.image_filename:
        filepath = os.path.join(UPLOAD_FOLDER, post.image_filename)
        if os.path.exists(filepath):
            os.remove(filepath)
    
    db.session.delete(post)
    db.session.commit()
    
    flash('Post deleted successfully!', 'success')
    return redirect(url_for('social.feed'))

@social_bp.route('/<int:post_id>/like', methods=['POST'])
@login_required
def like_post(post_id):
    post = Post.query.get_or_404(post_id)
    
    # Check if already liked
    existing_like = Like.query.filter_by(post_id=post_id, user_id=current_user.id).first()
    
    if existing_like:
        db.session.delete(existing_like)
        liked = False
    else:
        like = Like(post_id=post_id, user_id=current_user.id)
        db.session.add(like)
        liked = True
    
    db.session.commit()
    
    like_count = Like.query.filter_by(post_id=post_id).count()
    return jsonify({
        'liked': liked,
        'like_count': like_count
    })

@social_bp.route('/<int:post_id>/comment', methods=['POST'])
@login_required
def add_comment(post_id):
    post = Post.query.get_or_404(post_id)
    content = request.form.get('content')
    
    if not content or not content.strip():
        flash('Comment cannot be empty!', 'error')
        return redirect(url_for('social.view_post', post_id=post_id))
    
    comment = Comment(
        post_id=post_id,
        user_id=current_user.id,
        content=content
    )
    
    db.session.add(comment)
    db.session.commit()
    
    flash('Comment added successfully!', 'success')
    return redirect(url_for('social.view_post', post_id=post_id))

@social_bp.route('/comment/<int:comment_id>/delete', methods=['POST'])
@login_required
def delete_comment(comment_id):
    comment = Comment.query.get_or_404(comment_id)
    post_id = comment.post_id
    
    if comment.user_id != current_user.id and comment.post.user_id != current_user.id:
        flash('You can only delete your own comments!', 'error')
        return redirect(url_for('social.view_post', post_id=post_id))
    
    db.session.delete(comment)
    db.session.commit()
    
    flash('Comment deleted successfully!', 'success')
    return redirect(url_for('social.view_post', post_id=post_id))

@social_bp.route('/user/<int:user_id>')
@login_required
def user_profile(user_id):
    user = User.query.get_or_404(user_id)
    page = request.args.get('page', 1, type=int)
    posts = Post.query.filter_by(user_id=user_id).order_by(Post.created_at.desc()).paginate(page=page, per_page=10)
    
    # Get user's pets count
    pets_count = Pet.query.filter_by(owner_id=user_id).count()
    
    return render_template('social/user_profile.html', user=user, posts=posts, pets_count=pets_count)
