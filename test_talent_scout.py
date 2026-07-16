import unittest
import os
import json
import numpy as np
import cv2
from flask import Flask
from models import db, User, AthleteProfile, FitnessStats, TalentReport
from analysis.predictor import calculate_talent_report, scale_value
from analysis.video_analyzer import analyze_video

class TalentScoutTestCase(unittest.TestCase):
    def setUp(self):
        # Create a testing app
        self.app = Flask(__name__)
        self.app.config['TESTING'] = True
        self.app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
        self.app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
        
        db.init_app(self.app)
        
        self.app_context = self.app.app_context()
        self.app_context.push()
        
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()
        
        # Clean up any test videos
        if os.path.exists('test_raw.mp4'):
            try: os.remove('test_raw.mp4')
            except: pass
        if os.path.exists('test_proc.mp4'):
            try: os.remove('test_proc.mp4')
            except: pass

    def test_database_models_and_relationships(self):
        # Create User
        user = User(username='testathlete', email='athlete@test.com', password_hash='hashed_pw', role='athlete')
        db.session.add(user)
        db.session.commit()
        
        # Check User creation
        db_user = User.query.filter_by(username='testathlete').first()
        self.assertIsNotNone(db_user)
        self.assertEqual(db_user.email, 'athlete@test.com')
        self.assertEqual(db_user.role, 'athlete')

        # Add Profile
        profile = AthleteProfile(user_id=db_user.id, first_name='Alex', last_name='Smith', gender='Male', age=18, height=185.0, weight=80.0, wingspan=190.0)
        db.session.add(profile)
        db.session.commit()
        
        # Check profile link
        self.assertEqual(db_user.profile.first_name, 'Alex')
        
        # Add Fitness Stats
        stats = FitnessStats(user_id=db_user.id, vertical_jump=75.0, dash_40yd=4.6, agility_3cone=7.1, grip_strength=55.0, push_ups=45, beep_test=11)
        db.session.add(stats)
        db.session.commit()
        
        # Check stats link
        self.assertEqual(db_user.fitness_stats.vertical_jump, 75.0)

    def test_talent_predictor_scaling(self):
        # Test normal scaling
        self.assertEqual(scale_value(180, 160, 200), 50.0)
        self.assertEqual(scale_value(200, 160, 200), 100.0)
        self.assertEqual(scale_value(150, 160, 200), 0.0)
        
        # Test inverted scaling (for times, where smaller is better)
        self.assertEqual(scale_value(5.0, 6.0, 4.0, invert=True), 50.0)
        self.assertEqual(scale_value(4.0, 6.0, 4.0, invert=True), 100.0)
        self.assertEqual(scale_value(6.5, 6.0, 4.0, invert=True), 0.0)

    def test_talent_predictor_recommendations(self):
        # Create a mock tall, high jumping athlete (Should suit Basketball)
        class MockProfile:
            age = 18
            gender = 'Male'
            height = 202.0
            weight = 95.0
            wingspan = 208.0

        class MockStats:
            vertical_jump = 88.0
            dash_40yd = 5.0
            agility_3cone = 7.5
            grip_strength = 50.0
            push_ups = 30
            beep_test = 8

        report = calculate_talent_report(MockProfile(), MockStats(), None)
        self.assertIn(report['recommended_sport'], ['Basketball', 'Volleyball'])
        self.assertGreater(report['talent_score'], 75.0)

        # Create a mock fast sprinter (Should suit Sprinting)
        class MockProfileSprinter:
            age = 18
            gender = 'Male'
            height = 175.0
            weight = 72.0
            wingspan = 175.0

        class MockStatsSprinter:
            vertical_jump = 65.0
            dash_40yd = 4.4 # Extremely fast
            agility_3cone = 6.9
            grip_strength = 40.0
            push_ups = 20
            beep_test = 6

        report_sprinter = calculate_talent_report(MockProfileSprinter(), MockStatsSprinter(), None)
        self.assertEqual(report_sprinter['recommended_sport'], 'Sprinting')

    def test_opencv_video_analyzer_runs_successfully(self):
        # Build a temporary small raw video for tests (10 frames)
        width, height = 320, 240
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        video_writer = cv2.VideoWriter('test_raw.mp4', fourcc, 10.0, (width, height))
        
        # Generate frames with a moving rectangle (simulating a running athlete)
        for i in range(15):
            frame = np.zeros((height, width, 3), dtype=np.uint8)
            # Draw moving white square
            start_x = 20 + i * 15
            start_y = 60 + int(np.sin(i) * 10)
            cv2.rectangle(frame, (start_x, start_y), (start_x + 50, start_y + 80), (255, 255, 255), -1)
            video_writer.write(frame)
        video_writer.release()

        # Run analyzer
        metrics = analyze_video('test_raw.mp4', 'test_proc.mp4')
        
        # Verify output metrics
        self.assertIsNotNone(metrics)
        self.assertIn('agility_index', metrics)
        self.assertIn('intensity_index', metrics)
        self.assertIn('coordination_index', metrics)
        
        # Verify output video was written
        self.assertTrue(os.path.exists('test_proc.mp4'))

if __name__ == '__main__':
    unittest.main()
