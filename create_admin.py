import os
from werkzeug.security import generate_password_hash

from app import create_app
from database.db import db
from models.user import User, ROLE_ADMIN

# Load environment variables (e.g., admin credentials) from .env (already loaded in app)
admin_email = os.getenv('ADMIN_EMAIL', 'admin@intellihire.ai')
admin_password = os.getenv('ADMIN_PASSWORD', 'Admin@12345')
admin_name = os.getenv('ADMIN_NAME', 'System Administrator')

app = create_app()
with app.app_context():
    # Check if admin already exists
    existing = User.query.filter_by(email=admin_email).first()
    if existing:
        print('✅ Admin user already exists')
    else:
        admin_user = User(
            name=admin_name,
            email=admin_email,
            password_hash=generate_password_hash(admin_password),
            role=ROLE_ADMIN
        )
        db.session.add(admin_user)
        db.session.commit()
        print('✅ Admin user created')
