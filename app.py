import os
from flask import Flask
from flask_login import LoginManager
from models import db, User, Issue
from dotenv import load_dotenv

load_dotenv()

def create_app():
    app = Flask(__name__)
    
    # Configuration
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-civicvoice')
    basedir = os.path.abspath(os.path.dirname(__file__))
    
    database_url = os.environ.get('DATABASE_URL')
    if database_url and database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)
    
    app.config['SQLALCHEMY_DATABASE_URI'] = database_url or \
        'sqlite:///' + os.path.join(basedir, 'instance', 'civicvoice.db')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    # File upload configurations
    app.config['UPLOAD_FOLDER'] = os.path.join(basedir, 'static', 'uploads')
    app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024 # 5 MB max-limit
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(os.path.join(basedir, 'instance'), exist_ok=True)

    # Initialize Extensions
    db.init_app(app)
    
    login_manager = LoginManager()
    login_manager.login_view = 'login'
    login_manager.login_message_category = 'info'
    login_manager.init_app(app)
    
    from models import User, Issue
    
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))
    
    with app.app_context():
        db.create_all()

    # --- Routes ---
    from werkzeug.utils import secure_filename
    from flask import render_template, request, redirect, url_for, flash
    from flask_login import login_user, logout_user, login_required, current_user
    from models import Issue, Vote, Comment, Notification

    def allowed_file(filename):
        return '.' in filename and filename.rsplit('.', 1)[1].lower() in {'png', 'jpg', 'jpeg', 'gif'}

    @app.route('/')
    def index():
        # Fetch issues sorted by priority_score descending
        issues = Issue.query.order_by(Issue.priority_score.desc(), Issue.created_at.desc()).all()
        return render_template('index.html', issues=issues)

    @app.route('/register', methods=['GET', 'POST'])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for('index'))
            
        if request.method == 'POST':
            username = request.form.get('username')
            email = request.form.get('email')
            password = request.form.get('password')
            
            # Check if user exists
            if User.query.filter_by(username=username).first():
                flash('Username already exists.', 'danger')
                return redirect(url_for('register'))
            if User.query.filter_by(email=email).first():
                flash('Email already registered.', 'danger')
                return redirect(url_for('register'))
                
            new_user = User(username=username, email=email)
            new_user.set_password(password)
            
            db.session.add(new_user)
            db.session.commit()
            
            flash('Registration successful! Please log in.', 'success')
            return redirect(url_for('login'))
            
        return render_template('register.html')

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for('index'))
            
        if request.method == 'POST':
            username = request.form.get('username')
            password = request.form.get('password')
            remember = True if request.form.get('remember') else False
            
            user = User.query.filter_by(username=username).first()
            
            if user and user.check_password(password):
                login_user(user, remember=remember)
                next_page = request.args.get('next')
                flash('Logged in successfully.', 'success')
                return redirect(next_page if next_page else url_for('index'))
            else:
                flash('Login Unsuccessful. Please check username and password', 'danger')
                
        return render_template('login.html')

    @app.route('/logout')
    @login_required
    def logout():
        logout_user()
        flash('You have been logged out.', 'info')
        return redirect(url_for('index'))

    @app.route('/profile')
    @login_required
    def profile():
        user_issues = Issue.query.filter_by(user_id=current_user.id).order_by(Issue.created_at.desc()).all()
        return render_template('profile.html', user_issues=user_issues)
        
    @app.route('/issue/new', methods=['GET', 'POST'])
    @login_required
    def create_issue():
        if request.method == 'POST':
            title = request.form.get('title')
            category = request.form.get('category')
            description = request.form.get('description')
            latitude = request.form.get('latitude')
            longitude = request.form.get('longitude')
            
            image_file = request.files.get('image')
            image_filename = None
            
            if image_file and allowed_file(image_file.filename):
                filename = secure_filename(image_file.filename)
                # Create unique filename
                import uuid
                unique_filename = str(uuid.uuid4()) + "_" + filename
                image_file.save(os.path.join(app.config['UPLOAD_FOLDER'], unique_filename))
                image_filename = unique_filename
                
            new_issue = Issue(
                title=title,
                category=category,
                description=description,
                latitude=float(latitude) if latitude else None,
                longitude=float(longitude) if longitude else None,
                image_filename=image_filename,
                user_id=current_user.id
            )
            
            db.session.add(new_issue)
            db.session.commit()
            
            # Author gets initial reputation bonus for posting
            current_user.reputation_score += 5
            db.session.commit()
            
            flash('Issue reported successfully!', 'success')
            return redirect(url_for('index'))
            
        return render_template('create_issue.html')
        
    @app.route('/issue/<int:id>')
    def issue_detail(id):
        issue = Issue.query.get_or_404(id)
        current_vote = None
        if current_user.is_authenticated:
            current_vote = Vote.query.filter_by(user_id=current_user.id, issue_id=id).first()
            
        return render_template('detail.html', issue=issue, current_vote=current_vote)
        
    @app.route('/issue/<int:id>/vote', methods=['POST'])
    @login_required
    def vote_issue(id):
        issue = Issue.query.get_or_404(id)
        vote_type = int(request.form.get('vote_type')) # 1 or -1
        
        existing_vote = Vote.query.filter_by(user_id=current_user.id, issue_id=id).first()
        
        # User cannot vote on their own issue (optional rule, but good for rep abuse)
        if issue.user_id == current_user.id:
            flash('You cannot vote on your own issue.', 'warning')
            return redirect(url_for('issue_detail', id=id))

        author = User.query.get(issue.user_id)

        if existing_vote:
            if existing_vote.vote_type == vote_type:
                # Remove vote if clicking same button
                if vote_type == 1:
                    issue.upvotes -= 1
                    author.reputation_score -= 2 # Remove rep bonus
                else:
                    issue.downvotes -= 1
                db.session.delete(existing_vote)
                flash('Your vote was removed.', 'info')
            else:
                # Switch vote direction
                if vote_type == 1:
                    issue.upvotes += 1
                    issue.downvotes -= 1
                    author.reputation_score += 2
                else:
                    issue.upvotes -= 1
                    issue.downvotes += 1
                    author.reputation_score -= 2
                existing_vote.vote_type = vote_type
                flash('Your vote was changed.', 'success')
        else:
            # New vote
            new_vote = Vote(user_id=current_user.id, issue_id=id, vote_type=vote_type)
            db.session.add(new_vote)
            if vote_type == 1:
                issue.upvotes += 1
                author.reputation_score += 2
            else:
                issue.downvotes += 1
            flash('Vote recorded successfully.', 'success')
            
        issue.update_priority()
        db.session.commit()
        return redirect(url_for('issue_detail', id=id))

    @app.route('/issue/<int:id>/comment', methods=['POST'])
    @login_required
    def add_comment(id):
        issue = Issue.query.get_or_404(id)
        text = request.form.get('comment_text')
        
        if not text or len(text.strip()) == 0:
            flash('Comment cannot be empty.', 'danger')
            return redirect(url_for('issue_detail', id=id))
            
        comment = Comment(text=text, user_id=current_user.id, issue_id=id)
        issue.comment_count += 1
        db.session.add(comment)
        
        # Notification system (Notify author if someone else commented)
        if issue.user_id != current_user.id:
            notif_msg = f"{current_user.username} commented on your issue: '{issue.title}'"
            notif = Notification(user_id=issue.user_id, issue_id=id, message=notif_msg)
            db.session.add(notif)
            
        db.session.commit()
        flash('Comment added.', 'success')
        return redirect(url_for('issue_detail', id=id))
        
    @app.route('/issue/<int:id>/delete', methods=['POST'])
    @login_required
    def delete_issue(id):
        issue = Issue.query.get_or_404(id)
        if current_user.id != issue.user_id and not current_user.is_admin:
            flash('Unauthorized.', 'danger')
            return redirect(url_for('index'))
            
        db.session.delete(issue)
        db.session.commit()
        flash('Issue deleted.', 'info')
        return redirect(url_for('index'))

    @app.route('/admin/issue/<int:id>/status', methods=['POST'])
    @login_required
    def admin_update_status(id):
        if not current_user.is_admin:
            flash('Unauthorized.', 'danger')
            return redirect(url_for('index'))
            
        issue = Issue.query.get_or_404(id)
        new_status = request.form.get('status')
        if new_status in ['Pending', 'In Progress', 'Resolved']:
            issue.status = new_status
            
            # Notify author of status change
            notif_msg = f"Admin updated status of '{issue.title}' to {new_status}"
            notif = Notification(user_id=issue.user_id, issue_id=id, message=notif_msg)
            db.session.add(notif)
            
            db.session.commit()
            flash(f'Issue status updated to {new_status}.', 'success')
            
        return redirect(url_for('issue_detail', id=id))

    @app.route('/admin')
    @login_required
    def admin_dashboard():
        if not current_user.is_admin:
            flash('Access denied.', 'danger')
            return redirect(url_for('index'))
        
        users = User.query.all()
        issues = Issue.query.order_by(Issue.created_at.desc()).all()
        return render_template('admin.html', users=users, issues=issues)
    
    return app

app = create_app()

if __name__ == '__main__':
    app.run(debug=True, port=5000)
