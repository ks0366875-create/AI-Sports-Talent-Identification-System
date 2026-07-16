import os
import time
import json
import threading
from flask import Flask, render_template, redirect, url_for, request, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from models import db, User, AthleteProfile, FitnessStats, PerformanceVideo, TalentReport
from analysis.video_analyzer import analyze_video
from analysis.predictor import calculate_talent_report

app = Flask(__name__)
app.config['SECRET_KEY'] = 'ai-sports-talent-scout-super-secret-key-13579'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Configure Upload folders
UPLOAD_RAW_FOLDER = os.path.join('static', 'uploads', 'raw')
UPLOAD_PROCESSED_FOLDER = os.path.join('static', 'uploads', 'processed')
app.config['UPLOAD_RAW_FOLDER'] = UPLOAD_RAW_FOLDER
app.config['UPLOAD_PROCESSED_FOLDER'] = UPLOAD_PROCESSED_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB max upload size

# Create upload directories
os.makedirs(UPLOAD_RAW_FOLDER, exist_ok=True)
os.makedirs(UPLOAD_PROCESSED_FOLDER, exist_ok=True)

# Init extensions
db.init_app(app)
login_manager = LoginManager()
login_manager.login_view = 'login'
login_manager.init_app(app)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Create database tables
with app.app_context():
    db.create_all()
    # Check if a default admin exists, if not, create one
    if not User.query.filter_by(username='admin').first():
        hashed_pw = generate_password_hash('admin123')
        admin_user = User(username='admin', email='admin@talentscout.com', password_hash=hashed_pw, role='admin')
        db.session.add(admin_user)
        db.session.commit()
    # Check if a default coach exists, if not, create one
    if not User.query.filter_by(username='coach').first():
        hashed_pw = generate_password_hash('coach123')
        coach_user = User(username='coach', email='coach@talentscout.com', password_hash=hashed_pw, role='coach')
        db.session.add(coach_user)
        db.session.commit()

# --- Async Video Processing ---
def process_video_async(app_context, video_id, raw_path, processed_path):
    with app_context:
        try:
            # Let the database record update status
            time.sleep(1) # Small sleep for UI experience
            metrics = analyze_video(raw_path, processed_path)
            
            video = PerformanceVideo.query.get(video_id)
            if not video:
                return

            if metrics:
                video.agility_index = metrics['agility_index']
                video.intensity_index = metrics['intensity_index']
                video.coordination_index = metrics['coordination_index']
                video.processed_filename = os.path.basename(processed_path)
                video.status = 'completed'
                db.session.add(video)
                
                # Fetch profile and stats to run Talent Scoring Predictor
                profile = AthleteProfile.query.filter_by(user_id=video.user_id).first()
                stats = FitnessStats.query.filter_by(user_id=video.user_id).first()
                
                report_data = calculate_talent_report(profile, stats, metrics)
                
                # Create or update report
                report = TalentReport.query.filter_by(user_id=video.user_id).first()
                if not report:
                    report = TalentReport(user_id=video.user_id)
                
                report.talent_score = report_data['talent_score']
                report.recommended_sport = report_data['recommended_sport']
                report.sport_compatibility = report_data['sport_compatibility']
                report.feedback = report_data['feedback']
                
                db.session.add(report)
                db.session.commit()
            else:
                video.status = 'failed'
                db.session.add(video)
                db.session.commit()
        except Exception as e:
            print(f"Exception in async video thread: {str(e)}")
            try:
                video = PerformanceVideo.query.get(video_id)
                if video:
                    video.status = 'failed'
                    db.session.add(video)
                    db.session.commit()
            except Exception as inner_e:
                print(f"Failed to set status to failed: {str(inner_e)}")

# --- Routes ---

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        username = request.form.get('username').strip()
        email = request.form.get('email').strip()
        password = request.form.get('password')
        role = request.form.get('role', 'athlete')
        coach_code = request.form.get('coach_code', '').strip()
        
        # Check validation
        if not username or not email or not password:
            flash('All fields are required.', 'danger')
            return redirect(url_for('register'))
            
        if role == 'coach' and coach_code != 'COACH2026':
            flash('Invalid Coach Verification Code.', 'danger')
            return redirect(url_for('register'))
            
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('register'))
            
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
            return redirect(url_for('register'))
            
        hashed_pw = generate_password_hash(password)
        new_user = User(username=username, email=email, password_hash=hashed_pw, role=role)
        db.session.add(new_user)
        db.session.commit()
        
        # Create skeleton profile for athletes to store selected sport
        if role == 'athlete':
            primary_sport = request.form.get('primary_sport')
            skeleton_profile = AthleteProfile(
                user_id=new_user.id,
                first_name='',
                last_name='',
                gender='Male',
                age=18,
                height=170.0,
                weight=60.0,
                primary_sport=primary_sport
            )
            db.session.add(skeleton_profile)
            db.session.commit()
        
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))
        
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        username = request.form.get('username').strip()
        password = request.form.get('password')
        
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            flash(f'Welcome back, {user.username}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password.', 'danger')
            
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'athlete':
        return redirect(url_for('athlete_dashboard'))
    elif current_user.role in ['coach', 'admin']:
        return redirect(url_for('coach_dashboard'))
    return redirect(url_for('index'))

# --- Athlete Portal ---

@app.route('/athlete/dashboard')
@login_required
def athlete_dashboard():
    if current_user.role != 'athlete':
        flash('Access restricted to athletes.', 'warning')
        return redirect(url_for('dashboard'))
        
    profile = AthleteProfile.query.filter_by(user_id=current_user.id).first()
    stats = FitnessStats.query.filter_by(user_id=current_user.id).first()
    video = PerformanceVideo.query.filter_by(user_id=current_user.id).order_by(PerformanceVideo.created_at.desc()).first()
    report = TalentReport.query.filter_by(user_id=current_user.id).first()
    
    # Generate radar compatibility data if report exists
    compatibilities = {}
    dimension_scores = {}
    if report:
        try:
            compatibilities = json.loads(report.sport_compatibility)
            # Re-generate report metrics dictionary to get raw dimension scores
            report_data = calculate_talent_report(profile, stats, {
                'agility_index': video.agility_index or 50.0,
                'intensity_index': video.intensity_index or 50.0,
                'coordination_index': video.coordination_index or 50.0
            } if video else None)
            dimension_scores = report_data['dimension_scores']
        except Exception as e:
            print(f"Error loading report parameters: {str(e)}")

    return render_template('athlete_dashboard.html', 
                           profile=profile, 
                           stats=stats, 
                           video=video, 
                           report=report,
                           compatibilities=compatibilities,
                           dimension_scores=dimension_scores)

@app.route('/athlete/update_profile', methods=['POST'])
@login_required
def update_profile():
    if current_user.role != 'athlete':
        return jsonify({'error': 'Unauthorized'}), 403
        
    try:
        first_name = request.form.get('first_name').strip()
        last_name = request.form.get('last_name').strip()
        gender = request.form.get('gender')
        age = int(request.form.get('age'))
        height = float(request.form.get('height'))
        weight = float(request.form.get('weight'))
        wingspan = request.form.get('wingspan')
        wingspan = float(wingspan) if wingspan else None
        primary_sport = request.form.get('primary_sport')
        
        if not first_name or not last_name or not gender or not age or not height or not weight:
            flash('All profile fields are required.', 'danger')
            return redirect(url_for('athlete_dashboard'))
            
        profile = AthleteProfile.query.filter_by(user_id=current_user.id).first()
        if not profile:
            profile = AthleteProfile(user_id=current_user.id)
            
        profile.first_name = first_name
        profile.last_name = last_name
        profile.gender = gender
        profile.age = age
        profile.height = height
        profile.weight = weight
        profile.wingspan = wingspan
        profile.primary_sport = primary_sport
        
        db.session.add(profile)
        db.session.commit()
        
        # Trigger report update if stats exist
        stats = FitnessStats.query.filter_by(user_id=current_user.id).first()
        if stats:
            video = PerformanceVideo.query.filter_by(user_id=current_user.id).filter_by(status='completed').first()
            video_metrics = {
                'agility_index': video.agility_index or 50.0,
                'intensity_index': video.intensity_index or 50.0,
                'coordination_index': video.coordination_index or 50.0
            } if video else None
            
            report_data = calculate_talent_report(profile, stats, video_metrics)
            report = TalentReport.query.filter_by(user_id=current_user.id).first()
            if not report:
                report = TalentReport(user_id=current_user.id)
            report.talent_score = report_data['talent_score']
            report.recommended_sport = report_data['recommended_sport']
            report.sport_compatibility = report_data['sport_compatibility']
            report.feedback = report_data['feedback']
            db.session.add(report)
            db.session.commit()

        flash('Physical profile updated successfully.', 'success')
    except Exception as e:
        flash(f'Error updating profile: {str(e)}', 'danger')
        
    return redirect(url_for('athlete_dashboard'))

@app.route('/athlete/update_stats', methods=['POST'])
@login_required
def update_stats():
    if current_user.role != 'athlete':
        return jsonify({'error': 'Unauthorized'}), 403
        
    try:
        vertical_jump = request.form.get('vertical_jump')
        dash_40yd = request.form.get('dash_40yd')
        agility_3cone = request.form.get('agility_3cone')
        grip_strength = request.form.get('grip_strength')
        push_ups = request.form.get('push_ups')
        beep_test = request.form.get('beep_test')
        
        stats = FitnessStats.query.filter_by(user_id=current_user.id).first()
        if not stats:
            stats = FitnessStats(user_id=current_user.id)
            
        stats.vertical_jump = float(vertical_jump) if vertical_jump else None
        stats.dash_40yd = float(dash_40yd) if dash_40yd else None
        stats.agility_3cone = float(agility_3cone) if agility_3cone else None
        stats.grip_strength = float(grip_strength) if grip_strength else None
        stats.push_ups = int(push_ups) if push_ups else None
        stats.beep_test = int(beep_test) if beep_test else None
        
        db.session.add(stats)
        db.session.commit()
        
        # Trigger report update if profile exists
        profile = AthleteProfile.query.filter_by(user_id=current_user.id).first()
        if profile:
            video = PerformanceVideo.query.filter_by(user_id=current_user.id).filter_by(status='completed').first()
            video_metrics = {
                'agility_index': video.agility_index or 50.0,
                'intensity_index': video.intensity_index or 50.0,
                'coordination_index': video.coordination_index or 50.0
            } if video else None
            
            report_data = calculate_talent_report(profile, stats, video_metrics)
            report = TalentReport.query.filter_by(user_id=current_user.id).first()
            if not report:
                report = TalentReport(user_id=current_user.id)
            report.talent_score = report_data['talent_score']
            report.recommended_sport = report_data['recommended_sport']
            report.sport_compatibility = report_data['sport_compatibility']
            report.feedback = report_data['feedback']
            db.session.add(report)
            db.session.commit()

        flash('Fitness metrics updated successfully.', 'success')
    except Exception as e:
        flash(f'Error updating fitness stats: {str(e)}', 'danger')
        
    return redirect(url_for('athlete_dashboard'))

@app.route('/athlete/upload_video', methods=['POST'])
@login_required
def upload_video():
    if current_user.role != 'athlete':
        return jsonify({'error': 'Unauthorized'}), 403
        
    if 'video' not in request.files:
        flash('No video file selected.', 'danger')
        return redirect(url_for('athlete_dashboard'))
        
    file = request.files['video']
    if file.filename == '':
        flash('No file chosen.', 'danger')
        return redirect(url_for('athlete_dashboard'))
        
    # Check physical profile exists first
    profile = AthleteProfile.query.filter_by(user_id=current_user.id).first()
    if not profile:
        flash('Please fill in your physical profile before uploading video.', 'warning')
        return redirect(url_for('athlete_dashboard'))

    if file:
        filename = secure_filename(file.filename)
        timestamp = int(time.time())
        raw_name = f"{current_user.id}_{timestamp}_{filename}"
        processed_name = f"proc_{current_user.id}_{timestamp}_{filename}"
        
        raw_path = os.path.join(app.config['UPLOAD_RAW_FOLDER'], raw_name)
        processed_path = os.path.join(app.config['UPLOAD_PROCESSED_FOLDER'], processed_name)
        
        # Save raw video
        file.save(raw_path)
        
        # Record video in database with status 'processing'
        video = PerformanceVideo(
            user_id=current_user.id,
            raw_filename=raw_name,
            status='processing'
        )
        db.session.add(video)
        db.session.commit()
        
        # Spawn async thread for video analysis so the UI doesn't hang
        threading.Thread(
            target=process_video_async,
            args=(app.app_context(), video.id, raw_path, processed_path)
        ).start()
        
        flash('Video uploaded successfully. Motion capture AI analysis started.', 'info')
        
    return redirect(url_for('athlete_dashboard'))

@app.route('/athlete/video_status')
@login_required
def video_status():
    if current_user.role != 'athlete':
        return jsonify({'error': 'Unauthorized'}), 403
        
    video = PerformanceVideo.query.filter_by(user_id=current_user.id).order_by(PerformanceVideo.created_at.desc()).first()
    if not video:
        return jsonify({'status': 'none'})
        
    return jsonify({
        'status': video.status,
        'agility': video.agility_index,
        'intensity': video.intensity_index,
        'coordination': video.coordination_index
    })

# --- Coach / Admin Portal ---

@app.route('/coach/dashboard')
@login_required
def coach_dashboard():
    if current_user.role not in ['coach', 'admin']:
        flash('Access restricted to coaches and administrators.', 'warning')
        return redirect(url_for('dashboard'))
        
    # Get all athletes with reports
    athletes = User.query.filter_by(role='athlete').all()
    
    # Build a list of athletic data dictionaries for filtering
    athletes_data = []
    total_athletes = 0
    top_sport_counts = {}
    avg_score_sum = 0.0
    athletes_with_scores = 0

    for athlete in athletes:
        if not athlete.profile:
            continue  # Skip athletes who haven't set up profiles
            
        total_athletes += 1
        
        profile = athlete.profile
        stats = athlete.fitness_stats
        video = PerformanceVideo.query.filter_by(user_id=athlete.id).filter_by(status='completed').first()
        report = TalentReport.query.filter_by(user_id=athlete.id).first()
        
        score = report.talent_score if report else 0.0
        sport = report.recommended_sport if report else 'N/A'
        
        if report:
            avg_score_sum += score
            athletes_with_scores += 1
            top_sport_counts[sport] = top_sport_counts.get(sport, 0) + 1

        athletes_data.append({
            'user_id': athlete.id,
            'username': athlete.username,
            'first_name': profile.first_name,
            'last_name': profile.last_name,
            'gender': profile.gender,
            'age': profile.age,
            'height': profile.height,
            'weight': profile.weight,
            'talent_score': score,
            'recommended_sport': sport,
            'primary_sport': profile.primary_sport or 'None',
            'report_id': report.id if report else None,
            'video_status': video.status if video else 'none'
        })
        
    # Stats Summary
    avg_talent_score = round(avg_score_sum / athletes_with_scores, 1) if athletes_with_scores > 0 else 0.0
    top_sport = max(top_sport_counts, key=top_sport_counts.get) if top_sport_counts else 'None'
    
    # Get stats counts for dashboard
    counts = {
        'total_athletes': total_athletes,
        'avg_talent_score': avg_talent_score,
        'top_sport': top_sport,
        'pending_video_count': PerformanceVideo.query.filter_by(status='processing').count()
    }
    
    return render_template('coach_dashboard.html', athletes=athletes_data, counts=counts)

@app.route('/coach/athlete/<int:user_id>')
@login_required
def get_athlete_details(user_id):
    if current_user.role not in ['coach', 'admin']:
        return jsonify({'error': 'Unauthorized'}), 403
        
    athlete = User.query.get_or_404(user_id)
    if athlete.role != 'athlete' or not athlete.profile:
        return jsonify({'error': 'Not found'}), 404
        
    profile = athlete.profile
    stats = athlete.fitness_stats
    video = PerformanceVideo.query.filter_by(user_id=athlete.id).order_by(PerformanceVideo.created_at.desc()).first()
    report = TalentReport.query.filter_by(user_id=athlete.id).first()
    
    compatibilities = {}
    dimension_scores = {}
    if report:
        try:
            compatibilities = json.loads(report.sport_compatibility)
            # Re-generate report metrics dictionary to get raw dimension scores
            report_data = calculate_talent_report(profile, stats, {
                'agility_index': video.agility_index or 50.0,
                'intensity_index': video.intensity_index or 50.0,
                'coordination_index': video.coordination_index or 50.0
            } if video else None)
            dimension_scores = report_data['dimension_scores']
        except Exception as e:
            print(f"Error parsing coach data: {str(e)}")

    response = {
        'username': athlete.username,
        'email': athlete.email,
        'first_name': profile.first_name,
        'last_name': profile.last_name,
        'gender': profile.gender,
        'age': profile.age,
        'height': profile.height,
        'weight': profile.weight,
        'wingspan': profile.wingspan,
        'primary_sport': profile.primary_sport or 'None',
        'stats': {
            'vertical_jump': stats.vertical_jump if stats else None,
            'dash_40yd': stats.dash_40yd if stats else None,
            'agility_3cone': stats.agility_3cone if stats else None,
            'grip_strength': stats.grip_strength if stats else None,
            'push_ups': stats.push_ups if stats else None,
            'beep_test': stats.beep_test if stats else None,
        } if stats else None,
        'video': {
            'processed_filename': video.processed_filename,
            'status': video.status,
            'agility': video.agility_index,
            'intensity': video.intensity_index,
            'coordination': video.coordination_index
        } if video else None,
        'report': {
            'id': report.id,
            'talent_score': report.talent_score,
            'recommended_sport': report.recommended_sport,
            'compatibilities': compatibilities,
            'dimension_scores': dimension_scores,
            'feedback': report.feedback
        } if report else None
    }
    
    return jsonify(response)

@app.route('/coach/feedback/<int:report_id>', methods=['POST'])
@login_required
def submit_feedback(report_id):
    if current_user.role not in ['coach', 'admin']:
        return jsonify({'error': 'Unauthorized'}), 403
        
    report = TalentReport.query.get_or_404(report_id)
    feedback_text = request.form.get('feedback', '').strip()
    
    if feedback_text:
        report.feedback = feedback_text
        db.session.add(report)
        db.session.commit()
        flash('Coach feedback updated successfully.', 'success')
    else:
        flash('Feedback text cannot be empty.', 'warning')
        
    return redirect(url_for('coach_dashboard'))

# Run Flask server
if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
