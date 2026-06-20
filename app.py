import sys
import os
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime
from flask import Flask, jsonify
from flask_login import LoginManager
from flask_session import Session
from flask_cors import CORS
from flask_talisman import Talisman
from flask_migrate import Migrate
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from celery import Celery

# 📁 إعداد مسارات النظام
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(CURRENT_DIR)

if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR) 

if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR) 

from Transaction.database import db, User
from Transaction.config import Config

# 🚀 استيراد الـ Blueprints
from handlers.wallets import wallets_bp
from handlers.transfer import transfer_bp
from handlers.admin import admin_bp
from handlers.webhooks import webhooks_bp
from handlers.main import main_bp
from auth import auth_bp

# ⚙️ إعداد نظام Celery للتطوير المهام الفورية
celery = Celery(__name__)
celery.conf.update({
    'broker_url': Config.CELERY_BROKER_URL,
    'result_backend': Config.CELERY_RESULT_BACKEND,
    'task_always_eager': True,       # ✅ تنفيذ المهام فوراً
    'task_eager_propagates': True, 
})

# 🔒 إعداد نظام تحديد معدل الطلبات (Limiter)
limiter = Limiter(key_func=get_remote_address, storage_uri='memory://')

def create_app():
    app = Flask(__name__, template_folder=os.path.join(ROOT_DIR, 'templates'), static_folder=os.path.join(ROOT_DIR, 'static'))
    app.config.from_object(Config)
    
    # 🗄️ تهيئة قاعدة البيانات والتهجير
    db.init_app(app)
    Migrate(app, db, directory=os.path.join(CURRENT_DIR, 'migrations'))
    
    # 🛒 تهيئة جلسات النظام (Session Filesystem)
    Session(app)
    
    # 🌐 إعداد مشاركة الموارد (CORS)
    CORS(app, supports_credentials=True)
    
    # 🛡️ إعداد طبقة الحماية الأمنية (Talisman)
    Talisman(app, force_https=not app.debug, content_security_policy={
        'default-src': "'self'",
        'script-src': ["'self'", "'unsafe-inline'", 'cdnjs.cloudflare.com', 'js.stripe.com'],
        'style-src': ["'self'", "'unsafe-inline'", 'fonts.googleapis.com'],
        'font-src': ["'self'", 'fonts.gstatic.com'],
        'frame-src': ["'self'", 'js.stripe.com'],
    })
    
    # 🔑 تهيئة نظام إدارة تسجيل الدخول (Login Manager)
    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))
        
    # 🛑 تشغيل الـ Limiter لحماية الطلبات
    limiter.init_app(app)
    
    # 🧠 ربط مهام Celery بسياق تطبيق Flask
    class ContextTask(celery.Task):
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)
    celery.Task = ContextTask
    
    # 🗺️ تسجيل الـ Blueprints بالمسارات المعنية
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(main_bp)
    app.register_blueprint(transfer_bp, url_prefix='/transfer')
    app.register_blueprint(wallets_bp, url_prefix='/wallets')
    app.register_blueprint(webhooks_bp, url_prefix='/webhooks')
    
    # 🏥 فحص حالة عمل الخادم والمنصة
    @app.route('/health')
    def health():
        return jsonify({'status': 'healthy', 'timestamp': datetime.utcnow().isoformat()})
        
    # 🛠️ إنشاء الجداول والمستخدم الإداري الافتراضي الجديد
    with app.app_context():
        try:
            db.create_all()
            
            # 🔐 جلب كلمة المرور من متغيرات البيئة أو استخدام الافتراضية المطلوبة
            admin_password = os.environ.get('ADMIN_PASSWORD')
            if not admin_password:
                admin_password = 'mm12345in600a'  # 👈 كلمة المرور الخاصة بك
                os.environ['ADMIN_PASSWORD'] = admin_password
                
            # الفحص بالبريد الإلكتروني الجديد
            admin = User.query.filter_by(email='mdex4pl0e@example.com').first()
            if not admin:
                admin = User(
                    username='admin',
                    email='mdex4pl0e@example.com',     # 👈 البريد الإلكتروني الجديد المخصص
                    full_name='مدير النظام',
                    phone='+966500000000',
                    is_admin=True,
                    can_transfer=True,
                    can_add_user=True,
                    can_view_users=True,
                    can_active_wallet=True,
                    can_financial_trans=True,
                    can_wallet_address=True,
                    is_active=True
                )
                admin.set_password(admin_password)
                db.session.add(admin)
                db.session.commit()
                app.logger.info("✅ Super admin user created successfully with your custom credentials.")
        except Exception as e:
            db.session.rollback()
            print(f"⚠️ Database Initialization Warning: {e}")
            
    # 📝 إعداد نظام تسجيل التقارير وحفظ ملفات الـ Log في بيئة الإنتاج
    if not app.debug:
        log_dir = os.path.join(CURRENT_DIR, 'logs')
        os.makedirs(log_dir, exist_ok=True)
        file_handler = RotatingFileHandler(
            os.path.join(log_dir, 'app.log'),
            maxBytes=10 * 1024 * 1024,
            backupCount=10,
            encoding='utf-8'
        )
        file_handler.setFormatter(logging.Formatter(
            '%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]'
        ))
        file_handler.setLevel(logging.INFO)
        app.logger.addHandler(file_handler)
        app.logger.setLevel(logging.INFO)
        app.logger.info('🚀 Platform initialized successfully.')
        
    return app

app = create_app()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
