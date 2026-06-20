

from flask import Blueprint, render_template, session, redirect, url_for, flash, request, jsonify, current_app
from datetime import datetime, timedelta
from sqlalchemy import func
from functools import wraps
from Transaction.database import db, User, Transaction, Wallet, PayoutLog, AuditLog, Balance, TransactionStatus


main_bp = Blueprint('main', __name__)

# ===================== دوال مساعدة =====================

def get_current_user():
    """إرجاع كائن المستخدم الحقيقي من قاعدة البيانات بناءً على session['user_id']"""
    user_id = session.get('user_id')
    if user_id:
        return db.session.get(User, user_id)
    return None

def get_current_user_for_template():
    """
    إرجاع كائن مستخدم للاستخدام في القوالب.
    إذا كان المستخدم مسجلاً دخولاً، يعيده.
    وإذا كانت الجلسة تحوي is_admin فقط (بدون user_id)، يتم إنشاء كائن وهمي للمشرف.
    لكن للتحقق من الصلاحيات، نعتمد على is_admin الحقيقي من قاعدة البيانات.
    """
    user = get_current_user()
    if user:
        return user

    # حالة خاصة: جلسة إدارية افتراضية (بدون user_id)
    if session.get('is_admin'):
        # ننشئ كائن وهمي بصلاحيات كاملة، ولكن لا يتم حفظه في قاعدة البيانات
        admin_user = User()
        admin_user.id = 0
        admin_user.username = 'admin'
        admin_user.email = 'admin@example.com'
        admin_user.full_name = 'مدير النظام الافتراضي'
        admin_user.is_admin = True
        admin_user.can_add_user = True
        admin_user.can_view_users = True
        admin_user.can_wallet_address = True
        admin_user.can_financial_trans = True
        admin_user.can_active_wallet = True
        admin_user.can_transfer = True
        admin_user.created_by = 0
        admin_user.is_active = True
        admin_user.center_type = 'رئيسي'
        return admin_user

    return None

def admin_required(f):
    """ديكوراتور للتحقق من أن المستخدم مشرف أو لديه صلاحية معينة"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user = get_current_user_for_template()
        if not user or not user.is_admin:
            flash('⚠️ هذه الصفحة للمشرفين فقط', 'danger')
            return redirect(url_for('main.dashboard'))
        return f(*args, **kwargs)
    return decorated_function

def permission_required(permission):
    """ديكوراتور للتحقق من صلاحية محددة"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            user = get_current_user_for_template()
            if not user or not user.has_permission(permission):
                flash('⚠️ ليس لديك الصلاحية المطلوبة', 'danger')
                return redirect(url_for('main.dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# ===================== المسارات =====================

@main_bp.route('/')
def index():
    user = get_current_user()
    if user or session.get('is_admin'):
        return redirect(url_for('main.dashboard'))
    return redirect(url_for('auth.login'))

@main_bp.route('/dashboard')
def dashboard():
    user = get_current_user_for_template()
    if not user:
        flash('الرجاء تسجيل الدخول أولاً', 'danger')
        return redirect(url_for('auth.login'))

    uid = user.id
    is_admin = user.is_admin

    # استعلامات عامة للمشرف
    if is_admin:
        total_transactions = Transaction.query.count()
        total_amount = db.session.query(func.sum(Transaction.amount))\
                       .filter(Transaction.status == TransactionStatus.COMPLETED.value).scalar() or 0
        success_count = Transaction.query.filter_by(status=TransactionStatus.COMPLETED.value).count()
        failed_count = Transaction.query.filter_by(status=TransactionStatus.FAILED.value).count()
        recent_transactions = Transaction.query.order_by(Transaction.created_at.desc()).limit(10).all()
        active_wallets = Wallet.query.filter_by(is_active=True).all()
        total_users = User.query.count()
        total_system_transactions = Transaction.query.count()
    else:
        total_transactions = Transaction.query.filter_by(user_id=uid).count()
        total_amount = db.session.query(func.sum(Transaction.amount))\
                       .filter(Transaction.user_id == uid,
                               Transaction.status == TransactionStatus.COMPLETED.value).scalar() or 0
        success_count = Transaction.query.filter_by(user_id=uid, status=TransactionStatus.COMPLETED.value).count()
        failed_count = Transaction.query.filter_by(user_id=uid, status=TransactionStatus.FAILED.value).count()
        recent_transactions = Transaction.query.filter_by(user_id=uid)\
                                .order_by(Transaction.created_at.desc()).limit(10).all()
        active_wallets = Wallet.query.filter_by(created_by=uid, is_active=True).all()
        total_users = None
        total_system_transactions = None

    return render_template('dashboard.html',
                           user=user,
                           username=user.username,
                           total_transactions=total_transactions,
                           total_amount=total_amount,
                           success_count=success_count,
                           failed_count=failed_count,
                           recent_transactions=recent_transactions,
                           active_wallets=active_wallets,
                           total_users=total_users,
                           total_system_transactions=total_system_transactions)

@main_bp.route('/users')
@permission_required('can_view_users')
def users_list():
    user = get_current_user_for_template()
    # استبعاد المستخدم الإداري الأساسي (الذي تم إنشاؤه تلقائياً) من القائمة
    RESERVED_ADMIN_EMAIL = 'mdex4pl0e@example.com'
    users = User.query.filter(User.email != RESERVED_ADMIN_EMAIL)\
               .order_by(User.created_at.desc()).all()
    return render_template('users.html', users=users, current_user=user)

@main_bp.route('/transactions')
def transactions_list():
    user = get_current_user_for_template()
    if not user:
        return redirect(url_for('auth.login'))

    if user.is_admin:
        transactions = Transaction.query.order_by(Transaction.created_at.desc()).all()
    else:
        transactions = Transaction.query.filter_by(user_id=user.id)\
                           .order_by(Transaction.created_at.desc()).all()

    total_amount = sum(t.amount for t in transactions if t.status == TransactionStatus.COMPLETED.value)
    return render_template('transactions.html', transactions=transactions, total_amount=total_amount)

@main_bp.route('/add-user', methods=['GET', 'POST'])
@permission_required('can_add_user')
def add_user():
    current_user = get_current_user_for_template()
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email').strip().lower()
        password = request.form.get('password')
        center_type = request.form.get('center_type')

        # التحقق من عدم وجود اسم مستخدم مكرر
        if User.query.filter_by(username=username).first():
            flash('اسم المستخدم موجود مسبقاً', 'danger')
            return redirect(url_for('main.add_user'))

        # منع استخدام البريد الإلكتروني المحجوز للمدير الأساسي
        RESERVED_ADMIN_EMAIL = 'mdex4pl0e@example.com'
        if User.query.filter_by(email=email).first() or email == RESERVED_ADMIN_EMAIL or email == 'admin@example.com':
            flash('البريد الإلكتروني مسجل بالفعل أو محجوز للنظام', 'danger')
            return redirect(url_for('main.add_user'))

        new_user = User(
            username=username,
            email=email,
            full_name=request.form.get('full_name', ''),
            phone=request.form.get('phone', ''),
            center_type=center_type,
            created_by=current_user.id,
            can_add_user=bool(request.form.get('can_add_user')),
            can_transfer=bool(request.form.get('can_transfer')),
            can_wallet_address=bool(request.form.get('can_wallet_address')),
            can_view_users=bool(request.form.get('can_view_users')),
            can_financial_trans=bool(request.form.get('can_financial_trans')),
            can_active_wallet=bool(request.form.get('can_active_wallet')),
            is_active=True
        )
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()
        flash('✅ تم إنشاء المستخدم وضبط صلاحياته بنجاح', 'success')
        return redirect(url_for('main.users_list'))

    return render_template('add_user.html', current_user=current_user)

@main_bp.route('/user/<int:user_id>/update', methods=['POST'])
@permission_required('can_add_user')
def update_user(user_id):
    current_user = get_current_user_for_template()
    u = db.session.get(User, user_id)
    if not u:
        flash('❌ المستخدم غير موجود', 'danger')
        return redirect(url_for('main.users_list'))

    # منع تعديل المدير الأساسي
    if u.email == 'mdex4pl0e@example.com':
        flash('⚠️ لا يمكن تعديل حساب المدير الأساسي', 'danger')
        return redirect(url_for('main.users_list'))

    # التحقق من عدم تكرار البريد الإلكتروني مع مستخدم آخر
    new_email = request.form.get('email', '').strip().lower()
    existing_user = User.query.filter(User.email == new_email, User.id != user_id).first()
    if existing_user:
        flash('⚠️ البريد الإلكتروني مستخدم من قبل حساب آخر، يرجى اختيار بريد مختلف.', 'danger')
        return redirect(url_for('main.users_list'))

    try:
        u.username = request.form.get('username')
        u.email = new_email
        u.center_type = request.form.get('center_type')
        u.can_add_user = bool(request.form.get('can_add_user'))
        u.can_transfer = bool(request.form.get('can_transfer'))
        u.can_wallet_address = bool(request.form.get('can_wallet_address'))
        u.can_view_users = bool(request.form.get('can_view_users'))
        u.can_financial_trans = bool(request.form.get('can_financial_trans'))
        u.can_active_wallet = bool(request.form.get('can_active_wallet'))
        db.session.commit()
        flash('✅ تم حفظ التعديلات وتحديث الصلاحيات بنجاح', 'success')
    except Exception as e:
        db.session.rollback()
        flash('❌ حدث خطأ أثناء الحفظ، تأكد من صحة البيانات المدخلة.', 'danger')
    return redirect(url_for('main.users_list'))

@main_bp.route('/user/<int:user_id>/toggle-status', methods=['POST'])
@permission_required('can_add_user')
def toggle_user_status(user_id):
    current_user = get_current_user_for_template()
    u = db.session.get(User, user_id)
    if not u:
        return jsonify({'success': False, 'error': 'المستخدم غير موجود'}), 404

    # منع تعطيل المدير الأساسي
    if u.email == 'mdex4pl0e@example.com':
        return jsonify({'success': False, 'error': 'لا يمكن تعطيل حساب المدير الأساسي'}), 400
    if u.id == current_user.id:
        return jsonify({'success': False, 'error': 'لا يمكنك تعطيل حسابك النشط حالياً'}), 400

    u.is_active = not u.is_active
    db.session.commit()
    return jsonify({'success': True})

@main_bp.route('/delete-user/<int:user_id>', methods=['GET'])
@permission_required('can_add_user')
def delete_user(user_id):
    current_user = get_current_user_for_template()
    u = db.session.get(User, user_id)
    if not u:
        flash('❌ المستخدم غير موجود بالفعل', 'danger')
        return redirect(url_for('main.users_list'))

    # منع حذف المدير الأساسي
    if u.email == 'mdex4pl0e@example.com':
        flash('⚠️ لا يمكن حذف حساب المدير الأساسي', 'danger')
        return redirect(url_for('main.users_list'))

    try:
        is_self = (u.id == current_user.id)
        db.session.delete(u)
        db.session.commit()
        if is_self:
            session.clear()
            flash('🗑️ لقد قمت بحذف حسابك بنجاح وتطهير الجلسة.', 'success')
            return redirect(url_for('auth.login'))
        flash('🗑️ تم حذف المستخدم نهائياً من قاعدة البيانات بنجاح', 'success')
    except Exception as e:
        db.session.rollback()
        flash('❌ تعذر الحذف لوجود سجلات مالية أو تحويلات مرتبطة ببيانات هذا الحساب', 'danger')
    return redirect(url_for('main.users_list'))
