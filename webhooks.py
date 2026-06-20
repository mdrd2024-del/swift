from flask import Blueprint, request, jsonify, current_app
import stripe
import logging
from Transaction.database import db, Transaction, TransactionStatus  # ✅ استيراد TransactionStatus
from tasks.transfer_tasks import process_payout_async

webhooks_bp = Blueprint('webhooks', __name__)
logger = logging.getLogger(__name__)

@webhooks_bp.route('/stripe-webhook', methods=['POST'])
def stripe_webhook():
    payload = request.get_data(as_text=True)
    sig_header = request.headers.get('Stripe-Signature')

    # التحقق من وجود التواقيع المطلوبة
    if not sig_header:
        logger.warning("Missing Stripe signature header")
        return jsonify({'error': 'Missing signature'}), 400

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, current_app.config['STRIPE_WEBHOOK_SECRET']
        )
    except ValueError as e:
        logger.error(f"Invalid payload: {e}")
        return jsonify({'error': 'Invalid payload'}), 400
    except stripe.error.SignatureVerificationError as e:
        logger.error(f"Invalid signature: {e}")
        return jsonify({'error': 'Invalid signature'}), 400

    # معالجة الأحداث
    event_type = event['type']
    logger.info(f"Received Stripe webhook: {event_type}")

    if event_type == 'payment_intent.succeeded':
        intent = event['data']['object']
        payment_intent_id = intent['id']

        # البحث عن المعاملة باستخدام payment_intent_id
        transaction = Transaction.query.filter_by(payment_intent_id=payment_intent_id).first()

        if not transaction:
            logger.warning(f"Transaction not found for payment_intent: {payment_intent_id}")
            return jsonify({'status': 'ignored', 'reason': 'transaction not found'}), 200

        # التأكد من الحالة قبل التحديث (لتجنب التكرار)
        if transaction.status == TransactionStatus.PENDING:
            try:
                transaction.mark_paid(payment_intent_id)
                db.session.commit()  # حفظ التغيير قبل إطلاق المهمة
                # إطلاق مهمة الصرف غير المتزامنة
                process_payout_async.delay(transaction.id)
                logger.info(f"✅ Payment succeeded for transaction {transaction.id}")
            except Exception as e:
                db.session.rollback()
                logger.error(f"Failed to process successful payment: {e}")
                return jsonify({'error': 'Internal error'}), 500
        else:
            logger.info(f"Transaction {transaction.id} already in status {transaction.status}, ignoring")

    elif event_type == 'payment_intent.payment_failed':
        intent = event['data']['object']
        payment_intent_id = intent['id']
        transaction = Transaction.query.filter_by(payment_intent_id=payment_intent_id).first()
        if transaction and transaction.status == TransactionStatus.PENDING:
            transaction.fail("Payment failed according to Stripe webhook")
            db.session.commit()
            logger.warning(f"Payment failed for transaction {transaction.id}")

    # يمكن إضافة معالجة أحداث أخرى حسب الحاجة

    return jsonify({'status': 'ok'}), 200
