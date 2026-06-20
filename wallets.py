
from flask import Blueprint, render_template, request, flash, redirect, url_for, jsonify, session
from flask_login import login_required, current_user
from datetime import datetime, timedelta
from typing import Dict, Any
import hashlib
import logging
import re

from Transaction.database import db, Wallet, WalletVerificationStatus, AuditLog, User
from services.wallet_verification import WalletVerificationService
from middleware.permissions import permission_required
from middleware.rate_limit import limiter

wallets_bp = Blueprint('wallets', __name__)
logger = logging.getLogger(__name__)

# قائمة الشبكات المدعومة
SUPPORTED_NETWORKS = list(WalletVerificationService.SUPPORTED_NETWORKS.keys())
SUPPORTED_CURRENCIES = ['USD', 'EUR', 'GBP', 'SAR', 'AED', 'TRY', 'EGP']

def wallet_to_dict(wallet: Wallet) -> Dict[str, Any]:
    """تحويل كائن المحفظة إلى قاموس آمن للـ JSON"""
    return {
        'id': wallet.id,
        'wallet_name': wallet.wallet_name,
        'account_number_masked': wallet.account_number[-4:].rjust(len(wallet.account_number), '*')
        if wallet.account_number else None,
        'network': wallet.network,
        'currency': wallet.currency,
        'is_active': wallet.is_active,
        'verification_status': wallet.verification_status.value if wallet.verification_status else None,
        'verification_data': wallet.verification_data,
        'account_holder': wallet.account_holder,
        'verified_at': wallet.verified_at.isoformat() if wallet.verified_at else None,
        'created_at': wallet.created_at.isoformat() if wallet.created_at else None,
        'created_by': wallet.created_by,
        'risk_score': WalletVerificationService.calculate_risk_score({
            'verified': wallet.verification_status == WalletVerificationStatus.VERIFIED,
            'created_at': wallet.created_at.isoformat() if wallet.created_at else None,
            'verification_data': wallet.verification_data,
            'account_holder': wallet.account_holder
        })
    }

@wallets_bp.route('/')
@login_required
@permission_required('can_wallet_address')
def index():
    """عرض صفحة المحافظ الرئيسية"""
    return render_template('active_wallet.html')

@wallets_bp.route('/simple')
@login_required
@permission_required('can_wallet_address')
def simple_list():
    """عرض قائمة المحافظ بشكل مبسط"""
    wallets = Wallet.query.filter_by(created_by=current_user.id).all()
    return render_template('wallets.html', wallets=wallets)

@wallets_bp.route('/api/wallets/list', methods=['GET'])
@login_required
@permission_required('can_wallet_address')
@limiter.limit("30 per minute")
def api_list_wallets():
    """API لجلب قائمة المحافظ"""
    wallets = Wallet.query.filter_by(created_by=current_user.id)\
        .order_by(Wallet.created_at.desc()).all()
    return jsonify({
        'success': True,
        'wallets': [wallet_to_dict(w) for w in wallets],
        'count': len(wallets)
    })

@wallets_bp.route('/api/wallets/add', methods=['POST'])
@login_required
@permission_required('can_wallet_address')
@limiter.limit("10 per minute")
def api_add_wallet():
    """API لإضافة محفظة جديدة مع التحقق الكامل"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'بيانات غير صالحة'}), 400

        # استخراج البيانات مع التحقق
        wallet_name = data.get('wallet_name', '').strip()
        account_number = data.get('account_number', '').strip()
        network = data.get('network', '').strip().lower()
        currency = data.get('currency', 'USD').upper()
        auto_verify = data.get('auto_verify', True)
        is_active = data.get('is_active', True)
        bank_details = data.get('bank_details', {})
        account_holder = data.get('account_holder', '').strip()

        # التحقق من الحقول المطلوبة
        if not all([wallet_name, account_number, network]):
            return jsonify({'error': 'جميع الحقول مطلوبة (اسم المحفظة، رقم الحساب، الشبكة)'}), 400

        if len(wallet_name) < 3 or len(wallet_name) > 100:
            return jsonify({'error': 'اسم المحفظة يجب أن يكون بين 3 و 100 حرف'}), 400

        if network not in SUPPORTED_NETWORKS:
            return jsonify({'error': f'شبكة {network} غير مدعومة'}), 400

        if currency not in SUPPORTED_CURRENCIES:
            return jsonify({'error': f'عملة {currency} غير مدعومة'}), 400

        # التحقق من تكرار رقم الحساب
        account_hash = hashlib.sha256(account_number.encode()).hexdigest()
        existing = Wallet.query.filter_by(account_number_hash=account_hash).first()
        if existing:
            return jsonify({'error': 'رقم الحساب مستخدم مسبقاً'}), 400

        # إعداد بيانات التحقق
        verification_data = {}
        verification_status = WalletVerificationStatus.PENDING

        # التحقق من صيغة الحساب
        format_check = WalletVerificationService._check_format(network, account_number)
        if not format_check.get('valid'):
            return jsonify({
                'error': f'صيغة الحساب غير صالحة: {format_check.get("error")}'
            }), 400

        # التحقق الخارجي إذا كان مطلوباً
        if auto_verify:
            try:
                result = WalletVerificationService.verify_wallet(network, account_number)
                if result.get('verified'):
                    verification_status = WalletVerificationStatus.VERIFIED
                    verification_data = result.get('details', {})
                    if not account_holder:
                        account_holder = result.get('account_holder', account_holder)
                else:
                    verification_status = WalletVerificationStatus.FAILED
                    verification_data = {'error': result.get('error', 'فشل التحقق')}
            except Exception as e:
                logger.error(f"Verification error: {e}")
                verification_status = WalletVerificationStatus.FAILED
                verification_data = {'error': str(e)}
        else:
            verification_data = {'message': 'في انتظار التحقق اليدوي'}

        # إنشاء المحفظة
        wallet = Wallet(
            wallet_name=wallet_name,
            network=network,
            currency=currency,
            is_active=is_active,
            created_by=current_user.id,
            verification_status=verification_status,
            verification_data=verification_data
        )

        # تعيين البيانات المشفرة
        wallet.account_number = account_number
        wallet.account_holder = account_holder

        if bank_details and isinstance(bank_details, dict):
            wallet.bank_details = bank_details

        if verification_status == WalletVerificationStatus.VERIFIED:
            wallet.verified_at = datetime.utcnow()

        db.session.add(wallet)
        db.session.commit()

        # تسجيل في سجلات التدقيق
        audit = AuditLog(
            user_id=current_user.id,
            action='add_wallet',
            ip_address=request.remote_addr,
            details={
                'wallet_id': wallet.id,
                'network': network,
                'wallet_name': wallet_name,
                'verification_status': verification_status.value,
                'account_masked': account_number[-4:].rjust(len(account_number), '*')
            }
        )
        db.session.add(audit)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'تمت إضافة المحفظة بنجاح',
            'wallet': wallet_to_dict(wallet),
            'verification_status': verification_status.value
        }), 201

    except Exception as e:
        db.session.rollback()
        logger.error(f"Error adding wallet: {e}")
        return jsonify({'error': f'حدث خطأ: {str(e)}'}), 500

@wallets_bp.route('/api/wallets/<int:wallet_id>/verify', methods=['POST'])
@login_required
@permission_required('can_wallet_address')
@limiter.limit("5 per minute")
def api_verify_wallet(wallet_id):
    """التحقق من محفظة موجودة"""
    wallet = Wallet.query.get_or_404(wallet_id)

    # التحقق من الصلاحية
    if wallet.created_by != current_user.id and not current_user.is_admin:
        return jsonify({'error': 'غير مصرح لك بالتحقق من هذه المحفظة'}), 403

    try:
        result = WalletVerificationService.verify_wallet(
            wallet.network,
            wallet.account_number
        )

        if result.get('verified'):
            wallet.verification_status = WalletVerificationStatus.VERIFIED
            wallet.verification_data = result.get('details', {})
            if result.get('account_holder'):
                wallet.account_holder = result.get('account_holder')
            wallet.verified_at = datetime.utcnow()
        else:
            wallet.verification_status = WalletVerificationStatus.FAILED
            wallet.verification_data = {'error': result.get('error', 'فشل التحقق')}
            wallet.account_holder = None

        db.session.commit()

        # تسجيل التدقيق
        audit = AuditLog(
            user_id=current_user.id,
            action='verify_wallet',
            ip_address=request.remote_addr,
            details={
                'wallet_id': wallet.id,
                'status': wallet.verification_status.value,
                'verified': result.get('verified', False)
            }
        )
        db.session.add(audit)
        db.session.commit()

        return jsonify({
            'success': True,
            'verified': wallet.verification_status == WalletVerificationStatus.VERIFIED,
            'message': 'تم التحقق بنجاح' if wallet.verification_status == WalletVerificationStatus.VERIFIED
            else 'فشل التحقق',
            'account_holder': wallet.account_holder,
            'details': wallet.verification_data,
            'risk_score': WalletVerificationService.calculate_risk_score({
                'verified': wallet.verification_status == WalletVerificationStatus.VERIFIED,
                'created_at': wallet.created_at.isoformat() if wallet.created_at else None,
                'verification_data': wallet.verification_data,
                'account_holder': wallet.account_holder
            })
        })

    except Exception as e:
        logger.error(f"Verification error for wallet {wallet_id}: {e}")
        return jsonify({'error': f'فشل التحقق: {str(e)}'}), 500

@wallets_bp.route('/api/wallets/<int:wallet_id>/toggle', methods=['POST'])
@login_required
@permission_required('can_active_wallet')
@limiter.limit("10 per minute")
def api_toggle_wallet(wallet_id):
    """تفعيل/تعطيل محفظة"""
    wallet = Wallet.query.get_or_404(wallet_id)

    if wallet.created_by != current_user.id and not current_user.is_admin:
        return jsonify({'error': 'غير مصرح'}), 403

    wallet.is_active = not wallet.is_active
    db.session.commit()

    audit = AuditLog(
        user_id=current_user.id,
        action='toggle_wallet',
        ip_address=request.remote_addr,
        details={
            'wallet_id': wallet.id,
            'new_state': wallet.is_active,
            'network': wallet.network
        }
    )
    db.session.add(audit)
    db.session.commit()

    return jsonify({
        'success': True,
        'message': 'تم التفعيل' if wallet.is_active else 'تم التعطيل',
        'is_active': wallet.is_active
    })

@wallets_bp.route('/api/wallets/<int:wallet_id>/delete', methods=['DELETE'])
@login_required
@permission_required('can_wallet_address')
@limiter.limit("5 per minute")
def api_delete_wallet(wallet_id):
    """حذف محفظة"""
    wallet = Wallet.query.get_or_404(wallet_id)

    if wallet.created_by != current_user.id and not current_user.is_admin:
        return jsonify({'error': 'غير مصرح'}), 403

    # التحقق من عدم وجود معاملات معلقة مرتبطة
    from Transaction.database import Transaction, TransactionStatus
    pending_tx = Transaction.query.filter_by(
        recipient_account_hash=wallet.account_number_hash,
        status=TransactionStatus.PENDING
    ).first()

    if pending_tx:
        return jsonify({
            'error': 'لا يمكن حذف المحفظة لوجود معاملات معلقة مرتبطة بها'
        }), 400

    db.session.delete(wallet)
    db.session.commit()

    audit = AuditLog(
        user_id=current_user.id,
        action='delete_wallet',
        ip_address=request.remote_addr,
        details={'wallet_id': wallet_id, 'network': wallet.network}
    )
    db.session.add(audit)
    db.session.commit()

    return jsonify({'success': True, 'message': 'تم حذف المحفظة'})

@wallets_bp.route('/api/wallets/<int:wallet_id>/details', methods=['GET'])
@login_required
@permission_required('can_wallet_address')
def api_get_wallet_details(wallet_id):
    """الحصول على تفاصيل محفظة معينة"""
    wallet = Wallet.query.get_or_404(wallet_id)

    if wallet.created_by != current_user.id and not current_user.is_admin:
        return jsonify({'error': 'غير مصرح'}), 403

    return jsonify({
        'success': True,
        'wallet': wallet_to_dict(wallet),
        'bank_details': wallet.bank_details if wallet.network in ['wise', 'iban'] else None
    })

@wallets_bp.route('/add', methods=['GET', 'POST'])
@login_required
@permission_required('can_wallet_address')
def add_wallet_html():
    """صفحة HTML لإضافة محفظة"""
    if request.method == 'POST':
        try:
            wallet_name = request.form.get('wallet_name', '').strip()
            account_number = request.form.get('account_number', '').strip()
            network = request.form.get('network', '').strip().lower()
            currency = request.form.get('currency', 'USD').upper()
            auto_verify = request.form.get('auto_verify') == 'on'
            is_active = request.form.get('is_active') == 'on'
            account_holder = request.form.get('account_holder', '').strip()

            # التحقق من الحقول
            if not all([wallet_name, account_number, network]):
                flash('جميع الحقول مطلوبة', 'danger')
                return render_template('add_wallet.html',
                                       networks=SUPPORTED_NETWORKS,
                                       currencies=SUPPORTED_CURRENCIES)

            if network not in SUPPORTED_NETWORKS:
                flash(f'شبكة {network} غير مدعومة', 'danger')
                return render_template('add_wallet.html',
                                       networks=SUPPORTED_NETWORKS,
                                       currencies=SUPPORTED_CURRENCIES)

            if currency not in SUPPORTED_CURRENCIES:
                flash(f'عملة {currency} غير مدعومة', 'danger')
                return render_template('add_wallet.html',
                                       networks=SUPPORTED_NETWORKS,
                                       currencies=SUPPORTED_CURRENCIES)

            # التحقق من التكرار
            account_hash = hashlib.sha256(account_number.encode()).hexdigest()
            existing = Wallet.query.filter_by(account_number_hash=account_hash).first()
            if existing:
                flash('رقم الحساب مستخدم مسبقاً', 'danger')
                return render_template('add_wallet.html',
                                       networks=SUPPORTED_NETWORKS,
                                       currencies=SUPPORTED_CURRENCIES)

            # التحقق من الصيغة
            format_check = WalletVerificationService._check_format(network, account_number)
            if not format_check.get('valid'):
                flash(f'صيغة الحساب غير صالحة: {format_check.get("error")}', 'danger')
                return render_template('add_wallet.html',
                                       networks=SUPPORTED_NETWORKS,
                                       currencies=SUPPORTED_CURRENCIES)

            # إنشاء المحفظة
            wallet = Wallet(
                wallet_name=wallet_name,
                network=network,
                currency=currency,
                is_active=is_active,
                created_by=current_user.id,
                verification_status=WalletVerificationStatus.PENDING,
                verification_data={}
            )

            wallet.account_number = account_number
            if account_holder:
                wallet.account_holder = account_holder

            # التحقق الخارجي
            if auto_verify:
                try:
                    result = WalletVerificationService.verify_wallet(network, account_number)
                    if result.get('verified'):
                        wallet.verification_status = WalletVerificationStatus.VERIFIED
                        wallet.verification_data = result.get('details', {})
                        if not account_holder:
                            wallet.account_holder = result.get('account_holder')
                        wallet.verified_at = datetime.utcnow()
                    else:
                        wallet.verification_status = WalletVerificationStatus.FAILED
                        wallet.verification_data = {'error': result.get('error', 'فشل التحقق')}
                except Exception as e:
                    logger.error(f"Verification error: {e}")
                    wallet.verification_status = WalletVerificationStatus.FAILED
                    wallet.verification_data = {'error': str(e)}
            else:
                wallet.verification_data = {'message': 'في انتظار التحقق اليدوي'}

            db.session.add(wallet)
            db.session.commit()

            audit = AuditLog(
                user_id=current_user.id,
                action='add_wallet',
                ip_address=request.remote_addr,
                details={
                    'wallet_id': wallet.id,
                    'network': network,
                    'verification_status': wallet.verification_status.value
                }
            )
            db.session.add(audit)
            db.session.commit()

            flash('تمت إضافة المحفظة بنجاح', 'success')
            return redirect(url_for('wallets.index'))

        except Exception as e:
            db.session.rollback()
            logger.error(f"Error adding wallet: {e}")
            flash(f'حدث خطأ: {str(e)}', 'danger')
            return render_template('add_wallet.html',
                                   networks=SUPPORTED_NETWORKS,
                                   currencies=SUPPORTED_CURRENCIES)

    return render_template('add_wallet.html',
                           networks=SUPPORTED_NETWORKS,
                           currencies=SUPPORTED_CURRENCIES)

@wallets_bp.route('/api/wallets/stats', methods=['GET'])
@login_required
@permission_required('can_wallet_address')
def api_wallet_stats():
    """إحصائيات المحافظ"""
    total = Wallet.query.filter_by(created_by=current_user.id).count()
    verified = Wallet.query.filter_by(
        created_by=current_user.id,
        verification_status=WalletVerificationStatus.VERIFIED
    ).count()
    active = Wallet.query.filter_by(
        created_by=current_user.id,
        is_active=True
    ).count()

    return jsonify({
        'success': True,
        'stats': {
            'total': total,
            'verified': verified,
            'active': active,
            'pending': Wallet.query.filter_by(
                created_by=current_user.id,
                verification_status=WalletVerificationStatus.PENDING
            ).count(),
            'failed': Wallet.query.filter_by(
                created_by=current_user.id,
                verification_status=WalletVerificationStatus.FAILED
            ).count()
        }
    })

@wallets_bp.route('/api/wallets/expire-pending', methods=['POST'])
@login_required
@permission_required('can_wallet_address')
def expire_pending_wallets():
    """إلغاء المحافظ المعلقة التي تجاوزت 7 أيام"""
    if not current_user.is_admin:
        return jsonify({'error': 'غير مصرح'}), 403

    expiry_date = datetime.utcnow() - timedelta(days=7)
    pending_wallets = Wallet.query.filter(
        Wallet.verification_status == WalletVerificationStatus.PENDING,
        Wallet.created_at < expiry_date
    ).all()

    expired_count = 0
    for wallet in pending_wallets:
        wallet.verification_status = WalletVerificationStatus.FAILED
        wallet.verification_data = {
            'error': 'انتهت صلاحية التحقق (أكثر من 7 أيام)',
            'expired_at': datetime.utcnow().isoformat()
        }
        expired_count += 1

    db.session.commit()
    return jsonify({
        'success': True,
        'expired_count': expired_count,
        'message': f'تم إلغاء {expired_count} محافظ معلقة'
    })
