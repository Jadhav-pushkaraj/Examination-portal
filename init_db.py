import os
from flask import Flask
from models import db, User, Course

def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'mad1-emp-secret-key-2026'
    
    base_dir = os.path.abspath(os.path.dirname(__file__))
    app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{os.path.join(base_dir, 'database.sqlite3')}"
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    db.init_app(app)
    return app

def initialize_database():
    app = create_app()
    with app.app_context():
        db.create_all()

        admin = User.query.filter_by(username='admin').first()
        if not admin:
            admin = User(
                username='admin',
                email='admin@portal.iitm.ac.in',
                full_name='Portal Administrator',
                role='admin',
                is_approved=True,
                is_active=True
            )
            admin.set_password('admin123')
            db.session.add(admin)

        if Course.query.count() == 0:
            c1 = Course(
                course_code='CS2003',
                course_name='Modern Application Development I',
                description='Core course covering Python, Flask, Jinja2, SQLite, and Full-Stack Web Development.',
                status='Active'
            )
            c2 = Course(
                course_code='CS1001',
                course_name='Programming in Python',
                description='Foundational programming concepts, data structures, and procedural problem solving.',
                status='Active'
            )
            c3 = Course(
                course_code='CS2001',
                course_name='Database Management Systems',
                description='Relational databases, SQL queries, ER modeling, normalization, and transactions.',
                status='Active'
            )
            db.session.add_all([c1, c2, c3])

        db.session.commit()
        print("Database initialized successfully.")

if __name__ == '__main__':
    initialize_database()
