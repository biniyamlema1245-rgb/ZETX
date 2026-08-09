import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app import app
from models import db, User


with app.app_context():
    db.create_all()
    admin_email = os.getenv('DEMO_ADMIN_EMAIL')
    admin_password = os.getenv('DEMO_ADMIN_PASSWORD')
    if admin_email and admin_password and not User.query.filter_by(email=admin_email).first():
        admin = User(username='demo_admin', email=admin_email, is_admin=True)
        admin.set_password(admin_password)
        db.session.add(admin)
        db.session.commit()
    print('Database initialized.')