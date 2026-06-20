from flask import Blueprint, render_template, request, flash, redirect, url_for, session
from flask_login import login_required, current_user
from database import db, User
from services.audit_service import log_action
import os
from werkzeug.utils import secure_filename
from config import Config

kyc_bp = Blueprint('kyc', __name__)

# إعدادات رفع الملفات
UPLOAD_FOLDER = 'static/uploads/kyc'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'pdf'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@kyc_bp.route('/submit', methods=['GET', 'POST'])
@login_required
def submit_kyc():
    if current_user.kyc_status == 'approved':
        flash('تم التحقق من هويتك مسبقاً', 'info')
        return redirect(url_for('main.dashboard'))
    if request.method == 'POST':
        full_name = request.form.get('full_name')
        id_number = request.form.get('id_number')
        file = request.files.get('document')
        if not file or not allowed_file(file.filename):
            flash('يرجى رفع مستند صالح (صورة أو PDF)', 'danger')
            return redirect(url_for('kyc.submit_kyc'))
        filename = secure_filename(f"{current_user.id}_{file.filename}")
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)
        file.save(filepath)
        # تحديث بيانات المستخدم
        current_user.full_name = full_name
        current_user.kyc_status = 'pending'
        current_user.kyc_data = f"ID: {id_number}, Document: {filename}"
        current_user.kyc_submitted_at = datetime.utcnow()
        db.session.commit()
        log_action(current_user.id, 'kyc_submit', f"Submitted KYC with ID {id_number}")
        flash('تم إرسال طلب التحقق، سيتم مراجعته قريباً', 'success')
        return redirect(url_for('main.dashboard'))
    return render_template('kyc_form.html')

@kyc_bp.route('/status')
@login_required
def kyc_status():
    return render_template('kyc_status.html', user=current_user)

# لوحة إدارة KYC للمشرف فقط
@kyc_bp.route('/admin/review')
@login_required
def admin_review():
    if not current_user.is_admin:
        flash('غير مصرح', 'danger')
        return redirect(url_for('main.dashboard'))
    pending_users = User.query.filter_by(kyc_status='pending').all()
    return render_template('admin_kyc.html', users=pending_users)

@kyc_bp.route('/admin/approve/<int:user_id>')
@login_required
def approve_kyc(user_id):
    if not current_user.is_admin:
        flash('غير مصرح', 'danger')
        return redirect(url_for('main.dashboard'))
    user = User.query.get_or_404(user_id)
    user.kyc_status = 'approved'
    user.kyc_approved_at = datetime.utcnow()
    db.session.commit()
    log_action(current_user.id, 'kyc_approve', f"Approved KYC for user {user.email}")
    flash(f'تم الموافقة على طلب {user.username}', 'success')
    return redirect(url_for('kyc.admin_review'))

@kyc_bp.route('/admin/reject/<int:user_id>')
@login_required
def reject_kyc(user_id):
    if not current_user.is_admin:
        flash('غير مصرح', 'danger')
        return redirect(url_for('main.dashboard'))
    user = User.query.get_or_404(user_id)
    user.kyc_status = 'rejected'
    db.session.commit()
    log_action(current_user.id, 'kyc_reject', f"Rejected KYC for user {user.email}")
    flash(f'تم رفض طلب {user.username}', 'warning')
    return redirect(url_for('kyc.admin_review'))
