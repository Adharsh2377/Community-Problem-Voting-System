import os
from app import app, db
from models import User, Issue, Vote, Comment

def run_tests():
    print("Starting verification tests...")
    with app.app_context():
        # Setup test data
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            admin = User(username='admin', email='admin@civicvoice.local', is_admin=True)
            admin.set_password('admin123')
            db.session.add(admin)
            
        user1 = User.query.filter_by(username='testuser').first()
        if not user1:
            user1 = User(username='testuser', email='test@local', reputation_score=10)
            user1.set_password('password123')
            db.session.add(user1)
            
        db.session.commit()
        print("Users created.")
        
        issue1 = Issue.query.filter_by(title='Test Pothole').first()
        if not issue1:
            issue1 = Issue(
                title='Test Pothole',
                description='Large pothole on mainstream.',
                category='Road',
                latitude=13.0827,
                longitude=80.2707,
                user_id=user1.id
            )
            db.session.add(issue1)
            db.session.commit()
            print("Issue created.")
            
        print("Tests completed successfully!")

if __name__ == '__main__':
    run_tests()
