# Transaction/create_admin.py
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import db, User
from app import app

with app.app_context():
    # التحقق من وجود مستخدم مشرف
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        admin = User(
            username='admin',
            email='admin@example.com',
            full_name='مدير النظام',
            is_admin=True,
            is_active=True,
            can_view_users=1,
            can_add_user=1,
            can_transfer=1,
            can_wallet_address=1,
            can_financial_trans=1,
            can_active_wallet=1
        )
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()
        print("✅ تم إنشاء المستخدم المشرف:")
        print("   username: admin")
        print("   password: admin123")
    else:
        print("⚠️ المستخدم المشرف موجود مسبقاً")
