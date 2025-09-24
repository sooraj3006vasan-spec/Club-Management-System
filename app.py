# app.py - Main Flask Application File
import sys, os
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from functools import wraps

# Initialize Flask app
app = Flask(
    __name__,
    template_folder="../templates",
    static_folder="../static"
)
app.config['SECRET_KEY'] = 'your-secret-key-change-this'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///club_management.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize database
db = SQLAlchemy(app)

# ===============================
# DATABASE MODELS
# ===============================

class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='member', index=True)  # admin, lead, member
    department = db.Column(db.String(100), nullable=True, index=True)
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    phone = db.Column(db.String(15), nullable=True)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime, nullable=True)
    
    def __repr__(self):
        return f'<User {self.username}>'
    
    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

class Activity(db.Model):
    __tablename__ = 'activities'
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    submission_date = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    status = db.Column(db.String(20), default='pending', index=True)  # pending, approved, rejected
    points = db.Column(db.Integer, default=0)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    reviewed_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    review_date = db.Column(db.DateTime, nullable=True)
    review_comments = db.Column(db.Text, nullable=True)
    category = db.Column(db.String(100), nullable=True)
    priority = db.Column(db.String(20), default='medium')  # low, medium, high
    
    # Define relationships
    author = db.relationship('User', foreign_keys=[user_id], backref='authored_activities')
    reviewer = db.relationship('User', foreign_keys=[reviewed_by], backref='reviewed_activities')
    
    def __repr__(self):
        return f'<Activity {self.title}>'

class Event(db.Model):
    __tablename__ = 'events'
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    event_date = db.Column(db.DateTime, nullable=False, index=True)
    venue = db.Column(db.String(200), nullable=True)
    mode = db.Column(db.String(50), default='offline')
    status = db.Column(db.String(20), default='upcoming')
    max_participants = db.Column(db.Integer, nullable=True)
    registration_required = db.Column(db.Boolean, default=False)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    creator = db.relationship('User', backref='created_events')
    
    def __repr__(self):
        return f'<Event {self.title}>'

class Announcement(db.Model):
    __tablename__ = 'announcements'
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    priority = db.Column(db.String(20), default='normal')
    is_active = db.Column(db.Boolean, default=True)
    target_department = db.Column(db.String(100), nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    creator = db.relationship('User', backref='created_announcements')
    
    def __repr__(self):
        return f'<Announcement {self.title}>'

class MonthlyReport(db.Model):
    __tablename__ = 'monthly_reports'
    
    id = db.Column(db.Integer, primary_key=True)
    year = db.Column(db.Integer, nullable=False, index=True)
    month = db.Column(db.Integer, nullable=False, index=True)
    total_activities = db.Column(db.Integer, default=0)
    approved_activities = db.Column(db.Integer, default=0)
    rejected_activities = db.Column(db.Integer, default=0)
    total_points_awarded = db.Column(db.Integer, default=0)
    top_contributor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    active_members_count = db.Column(db.Integer, default=0)
    generated_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    top_contributor = db.relationship('User', backref='monthly_reports_won')
    
    __table_args__ = (db.UniqueConstraint('year', 'month', name='unique_year_month'),)

# ===============================
# HELPER FUNCTIONS
# ===============================

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'error')
            return redirect(url_for('login'))
        user = User.query.get(session['user_id'])
        if user.role not in ['admin', 'lead']:
            flash('You do not have permission to access this page.', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

def get_current_user():
    if 'user_id' in session:
        return User.query.get(session['user_id'])
    return None

# ===============================
# ROUTES
# ===============================

@app.route('/')
def index():
    return render_template('index.html')

# Authentication Routes
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        user = User.query.filter_by(username=username).first()
        
        if user and check_password_hash(user.password_hash, password):
            session['user_id'] = user.id
            session['username'] = user.username
            session['role'] = user.role
            flash(f'Welcome back, {user.username}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password.', 'error')
    
    return render_template('login.html')

@app.route('/dashboard')
@login_required
def dashboard():
    user = get_current_user()

    # Recent activities for this user
    user_activities = Activity.query.filter_by(user_id=user.id)\
        .order_by(Activity.submission_date.desc())\
        .limit(5).all()

    # Recent announcements (all departments or user's dept)
    recent_announcements = Announcement.query.filter(
        (Announcement.target_department == None) | 
        (Announcement.target_department == user.department)
    ).order_by(Announcement.created_at.desc()).limit(3).all()

    # Upcoming events
    upcoming_events = Event.query.filter(Event.event_date > datetime.utcnow())\
        .order_by(Event.event_date).limit(3).all()

    # Total approved points
    total_points = db.session.query(db.func.sum(Activity.points))\
        .filter_by(user_id=user.id, status='approved').scalar() or 0

    return render_template(
        'dashboard.html',
        user=user,
        activities=user_activities,
        announcements=recent_announcements,
        events=upcoming_events,
        total_points=total_points
    )

@app.route('/activities')
@login_required
def activities():
    user = get_current_user()

    # Show all activities, ordered by most recent
    all_activities = Activity.query.order_by(
        Activity.submission_date.desc()
    ).all()

    return render_template("activities.html", activities=all_activities, user=user)

@app.route('/leaderboard')
@login_required
def leaderboard():
    leaderboard_data = db.session.query(
        User.username.label("username"),
        User.department.label("department"),
        db.func.sum(Activity.points).label("total_points"),
        db.func.count(Activity.id).label("total_activities")
    ).join(Activity, User.id == Activity.user_id)\
     .filter(Activity.status == 'approved')\
     .group_by(User.id, User.username, User.department)\
     .order_by(db.func.sum(Activity.points).desc())\
     .all()

    return render_template("leaderboard.html", leaderboard=leaderboard_data)

@app.route('/events')
@login_required
def events():
    all_events = Event.query.order_by(Event.event_date.desc()).all()
    return render_template("events.html", events=all_events)

@app.route('/events/create', methods=['GET', 'POST'])
@admin_required
def create_event():
    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        event_date = datetime.strptime(request.form['event_date'], "%Y-%m-%dT%H:%M")
        venue = request.form['venue']
        mode = request.form['mode']
        max_participants = request.form.get('max_participants')

        new_event = Event(
            title=title,
            description=description,
            event_date=event_date,
            venue=venue,
            mode=mode,
            max_participants=int(max_participants) if max_participants else None,
            created_by=session['user_id']
        )
        db.session.add(new_event)
        db.session.commit()
        flash("Event created successfully!", "success")
        return redirect(url_for('events'))

    return render_template("create_event.html")

@app.route('/events/<int:event_id>/edit', methods=['GET', 'POST'])
@admin_required
def edit_event(event_id):
    event = Event.query.get_or_404(event_id)
    if request.method == 'POST':
        event.title = request.form['title']
        event.description = request.form['description']
        event.event_date = datetime.strptime(request.form['event_date'], "%Y-%m-%dT%H:%M")
        event.venue = request.form['venue']
        event.mode = request.form['mode']
        event.max_participants = request.form.get('max_participants') or None
        db.session.commit()
        flash("Event updated successfully!", "success")
        return redirect(url_for('events'))
    return render_template("edit_event.html", event=event)

@app.route('/events/<int:event_id>/delete', methods=['POST'])
@admin_required
def delete_event(event_id):
    event = Event.query.get_or_404(event_id)
    db.session.delete(event)
    db.session.commit()
    flash("Event deleted successfully!", "success")
    return redirect(url_for('events'))

@app.route('/announcements')
@login_required
def announcements():
    all_announcements = Announcement.query.order_by(Announcement.created_at.desc()).all()
    return render_template("announcements.html", announcements=all_announcements)

@app.route('/announcements/create', methods=['GET', 'POST'])
@admin_required
def create_announcement():
    if request.method == 'POST':
        title = request.form['title']
        content = request.form['content']
        priority = priority = request.form.get('priority', 'normal')
        target_department = request.form.get('target_department') or None
        new_announcement = Announcement(
            title=title,
            content=content,
            priority=priority,
            target_department=target_department,
            created_by=session['user_id']
        )
        db.session.add(new_announcement)
        db.session.commit()
        flash("Announcement created successfully!", "success")
        return redirect(url_for('announcements'))

    return render_template("create_announcement.html")

@app.route('/reports')
@admin_required
def reports():
    all_reports = MonthlyReport.query.order_by(
        MonthlyReport.year.desc(),
        MonthlyReport.month.desc()
    ).all()
    return render_template("reports.html", reports=all_reports)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        department = request.form['department']
        first_name = request.form['first_name']
        last_name = request.form['last_name']
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'error')
            return render_template('register.html')
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'error')
            return render_template('register.html')
        
        new_user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
            department=department,
            first_name=first_name,
            last_name=last_name
        )
        
        db.session.add(new_user)
        db.session.commit()
        
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/activities/submit', methods=['GET', 'POST'])
@login_required
def submit_activity():
    user = get_current_user()

    if request.method == 'POST':
        title = request.form['title']
        description = request.form['description']
        category = request.form.get('category')
        priority = request.form.get('priority', 'medium')

        new_activity = Activity(
            title=title,
            description=description,
            category=category,
            priority=priority,
            user_id=user.id
        )
        db.session.add(new_activity)
        db.session.commit()

        flash("Activity submitted successfully!", "success")
        return redirect(url_for('activities'))

    return render_template("submit_activity.html", user=user)

@app.route('/activities/<int:activity_id>/review', methods=['GET', 'POST'])
@admin_required
def review_activity(activity_id):
    activity = Activity.query.get_or_404(activity_id)
    reviewer = get_current_user()

    if request.method == 'POST':
        status = request.form['status']  # approved or rejected
        comments = request.form.get('comments', '')

        activity.status = status
        activity.review_comments = comments
        activity.reviewed_by = reviewer.id
        activity.review_date = datetime.utcnow()

        # If approved, assign points (default = 10 if not given)
        if status == "approved":
            points = request.form.get('points', 10)
            activity.points = int(points)

        db.session.commit()
        flash(f"Activity '{activity.title}' has been {status}.", "success")
        return redirect(url_for('activities'))

    return render_template("review_activity.html", activity=activity)

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

# ===============================
# INITIALIZATION AND MAIN
# ===============================

def create_admin_user():
    """Create default admin user if doesn't exist"""
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        admin = User(
            username='admin',
            email='admin@club.com',
            password_hash=generate_password_hash('admin123'),
            role='admin',
            department='Administration',
            first_name='Admin',
            last_name='User'
        )
        db.session.add(admin)
        db.session.commit()
        print("Default admin user created: username=admin, password=admin123")

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        create_admin_user()
    
    app.run(debug=True)
