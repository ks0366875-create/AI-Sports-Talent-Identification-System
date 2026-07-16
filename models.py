from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

db = SQLAlchemy()

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='athlete')  # athlete, coach, admin
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    profile = db.relationship('AthleteProfile', backref='user', uselist=False, cascade="all, delete-orphan")
    fitness_stats = db.relationship('FitnessStats', backref='user', uselist=False, cascade="all, delete-orphan")
    videos = db.relationship('PerformanceVideo', backref='user', lazy=True, cascade="all, delete-orphan")
    reports = db.relationship('TalentReport', backref='user', lazy=True, cascade="all, delete-orphan")

    def __repr__(self):
        return f"<User {self.username} ({self.role})>"

class AthleteProfile(db.Model):
    __tablename__ = 'athlete_profiles'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, unique=True)
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    gender = db.Column(db.String(20), nullable=False)  # Male, Female, Other
    age = db.Column(db.Integer, nullable=False)
    height = db.Column(db.Float, nullable=False)  # in cm
    weight = db.Column(db.Float, nullable=False)  # in kg
    wingspan = db.Column(db.Float, nullable=True)  # in cm
    primary_sport = db.Column(db.String(50), nullable=True)  # e.g., Cricket, Kabaddi, Volleyball

    def __repr__(self):
        return f"<AthleteProfile {self.first_name} {self.last_name}>"

class FitnessStats(db.Model):
    __tablename__ = 'fitness_stats'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, unique=True)
    vertical_jump = db.Column(db.Float, nullable=True)  # in cm
    dash_40yd = db.Column(db.Float, nullable=True)      # in seconds
    agility_3cone = db.Column(db.Float, nullable=True)  # in seconds
    grip_strength = db.Column(db.Float, nullable=True)  # in kg
    push_ups = db.Column(db.Integer, nullable=True)      # count in 1 min
    beep_test = db.Column(db.Integer, nullable=True)      # level reached
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f"<FitnessStats User ID {self.user_id}>"

class PerformanceVideo(db.Model):
    __tablename__ = 'performance_videos'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    raw_filename = db.Column(db.String(255), nullable=False)
    processed_filename = db.Column(db.String(255), nullable=True)
    agility_index = db.Column(db.Float, nullable=True)
    intensity_index = db.Column(db.Float, nullable=True)
    coordination_index = db.Column(db.Float, nullable=True)
    status = db.Column(db.String(20), default='pending')  # pending, processing, completed, failed
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<PerformanceVideo {self.raw_filename} ({self.status})>"

class TalentReport(db.Model):
    __tablename__ = 'talent_reports'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    talent_score = db.Column(db.Float, nullable=False)
    recommended_sport = db.Column(db.String(50), nullable=False)
    sport_compatibility = db.Column(db.Text, nullable=False)  # JSON-string of scores for each sport
    feedback = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<TalentReport User ID {self.user_id}: {self.recommended_sport} (Score: {self.talent_score})>"
