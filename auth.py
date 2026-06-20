from flask import Blueprint, render_template, request, redirect, url_for, flash, session, current_app
from datetime import datetime
import io
import base64
from flask_login import login_user, logout_user, login_required, current_user
from Transaction.database import db, User   # ✅ استيراد موحد

try:
    import pyotp
    PYOTP_AVAILABLE = True
except ImportError:
    PYOTP_AVAILABLE = False

try:
    import qrcode
    QRCODE_AVAILABLE = True
except ImportError:
    QRCODE_AVAILABLE = False

auth_bp = Blueprint('auth', __name__)   # ✅ تصحيح __name__

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('user_id'):
        return redirect(url_for('main.dashboard'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        # 1. التحقق من بيانات المشرف الافتراضي (طوارئ)
        if email == 'admin@example.com' and password == 'admin123':
            user = User.query.filter_by(email=email).first()
            if user:
                session['user_id'] = user.id
                session['user_name'] = user.username
                session['user_email'] = email
                session['is_admin'] = True
                session.pop('2fa_pending', None)
                flash('✅ تم الدخول الافتراضي بنجاح كمدير للنظام!', 'success')
                return redirect(url_for('main.dashboard'))

        # 2. التحقق من المستخدمين في قاعدة البيانات
        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            flash('❌ البريد الإلكتروني أو كلمة المرور غير صحيحة', 'danger')
            return redirect(url_for('auth.login'))

        if not user.is_active:
            flash('❌ الحساب معطل. يرجى التواصل مع الدعم', 'danger')
            return redirect(url_for('auth.login'))

        if user.locked_until and user.locked_until > datetime.utcnow():
            flash(f'🔒 الحساب مقفل حتى {user.locked_until.strftime("%H:%M")}', 'danger')
            return redirect(url_for('auth.login'))

        # تحديث بيانات الدخول الناجح
        user.last_login = datetime.utcnow()
        user.last_ip = request.remote_addr
        user.failed_login_attempts = 0
        db.session.commit()

        # بناء الجلسة
        session['user_id'] = user.id
        session['user_name'] = user.username
        session['user_email'] = user.email
        session['is_admin'] = user.is_admin

        if user.two_factor_enabled and PYOTP_AVAILABLE:
            session['2fa_pending'] = True
            flash('🔐 الرجاء إدخال رمز المصادقة الثنائية', 'info')
            return redirect(url_for('auth.two_factor'))

        flash(f'✅ مرحباً {user.full_name or user.username}', 'success')
        return redirect(url_for('main.dashboard'))

    return render_template('login.html')

@auth_bp.route('/2fa', methods=['GET', 'POST'])
def two_factor():
    if not session.get('user_id') or not session.get('2fa_pending'):
        return redirect(url_for('auth.login'))

    user = db.session.get(User, session['user_id'])
    if not user or not user.two_factor_enabled:
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        token = request.form.get('token', '').strip()
        backup = request.form.get('backup_code', '').strip()

        if token and user.verify_2fa(token):
            session.pop('2fa_pending', None)
            session['2fa_verified'] = True
            flash('✅ تم التحقق بنجاح', 'success')
            return redirect(url_for('main.dashboard'))
        elif backup and backup in (user.backup_codes or []):
            codes = list(user.backup_codes)
            codes.remove(backup)
            user.backup_codes = codes
            db.session.commit()
            session.pop('2fa_pending', None)
            session['2fa_verified'] = True
            flash('✅ تم التحقق باستخدام رمز النسخ الاحتياطي', 'success')
            return redirect(url_for('main.dashboard'))
        else:
            flash('❌ رمز غير صحيح', 'danger')

    return render_template('two_factor.html')

@auth_bp.route('/setup-2fa', methods=['GET', 'POST'])
def setup_2fa():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('auth.login'))

    user = db.session.get(User, user_id)
    if not user:
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        token = request.form.get('token', '')
        if user.verify_2fa(token):
            backup_codes = user.generate_backup_codes()
            db.session.commit()
            flash('✅ تم تفعيل المصادقة الثنائية بنجاح', 'success')
            return render_template('backup_codes.html', codes=backup_codes)
        else:
            flash('❌ رمز غير صحيح', 'danger')

    if not user.two_factor_secret:
        user.enable_2fa()
        db.session.commit()

    if not PYOTP_AVAILABLE:
        flash('⚠️ مكتبة pyotp غير مثبتة، لا يمكن تفعيل المصادقة الثنائية', 'danger')
        return redirect(url_for('main.dashboard'))

    totp = pyotp.TOTP(user.two_factor_secret)
    provisioning_uri = totp.provisioning_uri(user.email, issuer_name="MoneyTransfer")
    qr_base64 = None
    if QRCODE_AVAILABLE:
        qr = qrcode.make(provisioning_uri)
        buffered = io.BytesIO()
        qr.save(buffered, format="PNG")
        qr_base64 = base64.b64encode(buffered.getvalue()).decode()
    else:
        flash('⚠️ مكتبة qrcode غير مثبتة، لا يمكن عرض رمز QR.', 'warning')

    return render_template('setup_2fa.html', qr_code=qr_base64, secret=user.two_factor_secret)

@auth_bp.route('/logout')
def logout():
    session.clear()
    flash('👋 تم تسجيل الخروج بنجاح', 'success')
    return redirect(url_for('auth.login'))
