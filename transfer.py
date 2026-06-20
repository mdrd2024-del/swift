from flask import Blueprint, render_template, request, flash, redirect, url_for, session
from flask_login import login_required, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, DecimalField, SelectField, SubmitField, HiddenField
from wtforms.validators import DataRequired, Length, NumberRange, Email
from datetime import datetime
import logging
import stripe
import hashlib
from decimal import Decimal

from Transaction.database import db, Transaction, Wallet, TransactionStatus, AuditLog, WalletVerificationStatus
from Transaction.config import Config
from services.stripe_service import create_payment_intent, retrieve_payment_intent
from tasks.transfer_tasks import process_payout_async
from middleware.rate_limit import transfer_limit
from middleware.permissions import permission_required

# تصحيح تعريف الـ Blueprint والـ Logger
transfer_bp = Blueprint('transfer', __name__)
logger = logging.getLogger(__name__)

# --- دالة التحقق من صحة رقم البطاقة (Luhn Algorithm) ---
def validate_luhn(card_number: str) -> bool:
    """التحقق من صحة رقم بطاقة الائتمان باستخدام خوارزمية Luhn"""
    try:
        digits = [int(c) for c in card_number if c.isdigit()]
        odd_digits = digits[-1::-2]
        even_digits = digits[-2::-2]
        total = sum(odd_digits)
        for d in even_digits:
            total += sum(divmod(d * 2, 10))
        return total % 10 == 0
    except ValueError:
        return False

# --- دالة محاكاة لمعالجة الدفع المباشر ---
def charge_card(**kwargs):
    """
    هذه الدالة يجب أن تربطها ببوابة الدفع الخاصة بك في حال الدفع المباشر.
    ملاحظة أمنية: يفضل دائماً استخدام معالجة الـ Tokens (مثل الدالة الأولى عبر Stripe).
    """
    try:
        # هنا تضع كود الاتصال بـ API بوابة الدفع (مثلاً Stripe API المباشر أو Checkout)
        # كمثال افتراضي سنعتبرها ناجحة دائماً إذا كان الرقم صالحاً
        return {"success": True, "transaction_id": "ch_mock_12345"}
    except Exception as e:
        return {"success": False, "error": str(e)}

class TransferForm(FlaskForm):
    payment_method_id = HiddenField('payment_method_id', validators=[DataRequired()])
    recipient_account = SelectField('المحفظة المستلمة', validators=[DataRequired()], coerce=int)
    recipient_name = StringField('اسم المستلم', validators=[DataRequired(), Length(max=100)])
    recipient_email = StringField('البريد الإلكتروني', validators=[DataRequired(), Email()])
    recipient_phone = StringField('رقم الجوال', validators=[DataRequired(), Length(min=10, max=20)])
    amount = DecimalField('المبلغ (دولار)', validators=[
        DataRequired(), 
        NumberRange(min=Config.MIN_TRANSFER_AMOUNT, max=Config.MAX_TRANSFER_AMOUNT)
    ])
    submit = SubmitField('تأكيد التحويل')

# -------------------------------------------------------------
# الطريقة الأولى (الآمنة والموصى بها عبر Stripe Intents)
# -------------------------------------------------------------
@transfer_bp.route('/send', methods=['GET', 'POST'])
@login_required
@permission_required('can_transfer')
@transfer_limit
def handle_transfer():
    # عرض المحافظ الموثقة والنشطة
    wallets = Wallet.query.filter_by(is_active=True, verification_status=WalletVerificationStatus.VERIFIED).all()
    form = TransferForm()
    form.recipient_account.choices = [(w.id, f"{w.account_number[-4:]} - {w.wallet_name}") for w in wallets]

    if form.validate_on_submit():
        # Idempotency لمنع تكرار العملية عند تحديث الصفحة
        idempotency_key = hashlib.sha256(
            f"{current_user.id}-{form.amount.data}-{form.recipient_account.data}-{datetime.utcnow().date()}".encode()
        ).hexdigest()
        
        existing = Transaction.query.filter_by(idempotency_key=idempotency_key).first()
        if existing:
            flash('تم تقديم هذا الطلب مسبقاً', 'warning')
            return redirect(url_for('transfer.handle_transfer'))

        wallet = Wallet.query.get(form.recipient_account.data)
        if not wallet or not wallet.is_active:
            flash('المحفظة غير موجودة أو غير نشطة', 'danger')
            return redirect(url_for('transfer.handle_transfer'))

        amount = form.amount.data
        fee = round(amount * Decimal(str(Config.TRANSFER_FEE_PERCENT / 100)), 2)
        net_amount = amount - fee

        # إنشاء المعاملة في قاعدة البيانات
        transaction = Transaction(
            user_id=current_user.id,
            amount=float(amount),
            fee=float(fee),
            net_amount=float(net_amount),
            recipient_account_hash=wallet.account_number_hash,
            recipient_name=form.recipient_name.data.strip(),
            recipient_email=form.recipient_email.data.strip(),
            recipient_phone=form.recipient_phone.data.strip(),
            status=TransactionStatus.PENDING,
            idempotency_key=idempotency_key
        )

        try:
            with db.session.begin():
                db.session.add(transaction)
                db.session.flush()  # للحصول على transaction.id قبل Stripe

                # إنشاء PaymentIntent
                stripe_result = create_payment_intent(
                    amount_usd=float(amount),
                    customer_email=form.recipient_email.data,
                    payment_method_id=form.payment_method_id.data,
                    metadata={'transaction_id': transaction.id, 'user_id': current_user.id}
                )

            if not stripe_result['success']:
                transaction.fail(f"Stripe error: {stripe_result.get('error')}")
                db.session.commit()
                flash(f'فشل في إنشاء جلسة الدفع: {stripe_result.get("error")}', 'danger')
                return redirect(url_for('transfer.handle_transfer'))

            intent = stripe_result['intent']
            confirm = stripe.PaymentIntent.confirm(
                intent.id, 
                return_url=url_for('transfer.payment_callback', _external=True)
            )

            if confirm.status == 'succeeded':
                transaction.mark_paid(intent.id)
                db.session.commit()
                process_payout_async.delay(transaction.id)
                flash('تم الدفع بنجاح، جاري معالجة التحويل', 'success')
                return redirect(url_for('transfer.handle_transfer'))
                
            elif confirm.status == 'requires_action':
                session['pending_transaction_id'] = transaction.id
                db.session.commit()
                return redirect(confirm.next_action.redirect_to_url.url)
            else:
                transaction.fail(f"حالة غير متوقعة: {confirm.status}")
                db.session.commit()
                flash('فشل الدفع، حاول مرة أخرى', 'danger')
                return redirect(url_for('transfer.handle_transfer'))

        except stripe.error.CardError as e:
            transaction.fail(e.user_message)
            db.session.commit()
            flash(f'فشل الدفع: {e.user_message}', 'danger')
            return redirect(url_for('transfer.handle_transfer'))
        except Exception as e:
            db.session.rollback()
            logger.error(f"Payment error: {e}")
            flash('حدث خطأ أثناء الدفع', 'danger')
            return redirect(url_for('transfer.handle_transfer'))

    # عرض آخر 20 معاملة للمستخدم
    transactions = Transaction.query.filter_by(user_id=current_user.id)\
        .order_by(Transaction.created_at.desc()).limit(20).all()
        
    return render_template('transfer.html', form=form, wallets=wallets, transactions=transactions, stripe_publishable_key=Config.STRIPE_PUBLISHABLE_KEY)

@transfer_bp.route('/payment-callback')
@login_required
def payment_callback():
    payment_intent_id = request.args.get('payment_intent_id')
    if not payment_intent_id:
        flash('بيانات غير كاملة', 'danger')
        return redirect(url_for('transfer.handle_transfer'))

    transaction = Transaction.query.filter_by(payment_intent_id=payment_intent_id).first()
    if not transaction or transaction.user_id != current_user.id:
        flash('لم يتم العثور على المعاملة أو غير مصرح', 'danger')
        return redirect(url_for('transfer.handle_transfer'))

    try:
        intent = retrieve_payment_intent(payment_intent_id)
        if intent['success'] and intent['intent'].status == 'succeeded':
            with db.session.begin():
                transaction.mark_paid(payment_intent_id)
            process_payout_async.delay(transaction.id)
            flash('تم تأكيد الدفع، جاري إكمال التحويل', 'success')
        else:
            transaction.fail(f"حالة الدفع: {intent['intent'].status if intent['success'] else 'غير معروفة'}")
            db.session.commit()
            flash('فشل تأكيد الدفع', 'danger')
    except Exception as e:
        db.session.rollback()
        logger.error(f"Callback error: {e}")
        flash('حدث خطأ', 'danger')
        
    return redirect(url_for('transfer.handle_transfer'))

# -------------------------------------------------------------
# الطريقة الثانية (تم تغيير اسم المسار والدالة لـ /send-direct لتجنب التضارب وتأمينها)
# -------------------------------------------------------------
@transfer_bp.route('/send-direct', methods=['POST'])
@login_required
def handle_direct_transfer():
    # جمع البيانات من النموذج والتحقق منها
    first_name = request.form.get('first_name', '').strip()
    last_name = request.form.get('last_name', '').strip()
    phone = request.form.get('phone', '').strip()
    card_number = request.form.get('card_number', '').replace(' ', '')
    expiry = request.form.get('expiry', '').strip()
    cvv = request.form.get('cvv', '').strip()
    amount_raw = request.form.get('amount', '0')
    recipient_account = request.form.get('recipient_account', '').strip()
    zip_code = request.form.get('zip_code', '').strip()
    email = request.form.get('email', '').strip()

    # 1. التحقق من ملء جميع الحقول الإلزامية
    if not all([first_name, last_name, phone, card_number, expiry, cvv, amount_raw, recipient_account]):
        flash('جميع الحقول المطلوبة يجب تعبئتها', 'error')
        return redirect(url_for('transfer.handle_transfer'))

    # التحقق من صحة تحويل المبلغ لرقم
    try:
        amount = float(amount_raw)
        if amount <= 0:
            raise ValueError
    except ValueError:
        flash('مبلغ التحويل غير صالح', 'error')
        return redirect(url_for('transfer.handle_transfer'))

    # 2. التحقق من صحة رقم البطاقة باستخدام خوارزمية Luhn المصححة أعلاه
    if not validate_luhn(card_number):
        flash('رقم البطاقة غير صحيح أو غير صالح', 'error')
        return redirect(url_for('transfer.handle_transfer'))

    # 3. استدعاء خدمة الدفع
    result = charge_card(
        card_number=card_number,
        expiry=expiry,
        cvv=cvv,
        amount=amount,
        full_name=f"{first_name} {last_name}",
        email=email,
        phone=phone,
        zip_code=zip_code,
        recipient_account=recipient_account
    )

    if result['success']:
        flash('تمت عملية التحويل بنجاح ✅', 'success')
    else:
        flash(f'فشل التحويل: {result.get("error", "خطأ غير معروف")}', 'error')

    return redirect(url_for('transfer.handle_transfer'))
