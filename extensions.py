from flask_login import LoginManager

# إنشاء كائن LoginManager واحد مشترك للتطبيق بأكمله
login_manager = LoginManager()
login_manager.login_view = 'auth.login'          # اسم نقطة نهاية تسجيل الدخول
login_manager.login_message = 'الرجاء تسجيل الدخول أولاً'
login_manager.login_message_category = 'warning'
