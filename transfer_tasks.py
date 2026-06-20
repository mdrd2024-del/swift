from celery import shared_task
from flask import current_app
from Transaction.database import db, Transaction, Wallet, PayoutLog, TransactionStatus
from services.payout_dispatcher import dispatch_payout
from services.stripe_service import refund_payment
import logging
from decimal import Decimal

logger = logging.getLogger(__name__)

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def process_payout_async(self, transaction_id):
    with current_app.app_context():
        transaction = Transaction.query.get(transaction_id)
        if not transaction:
            logger.error(f"Transaction {transaction_id} not found")
            return {'success': False, 'error': 'Transaction not found'}

        if transaction.status not in (TransactionStatus.PAID, TransactionStatus.PROCESSING):
            logger.warning(f"Transaction {transaction_id} in state {transaction.status}, skipping")
            return {'success': False, 'error': 'Invalid state'}

        transaction.start_processing()
        db.session.commit()

        # البحث عن المحفظة باستخدام التجزئة
        wallet = Wallet.query.filter_by(
            account_number_hash=transaction.recipient_account_hash,
            is_active=True
        ).first()

        if not wallet:
            transaction.fail("المحفظة غير موجودة أو غير نشطة")
            db.session.commit()
            # استرداد المبلغ (المبلغ الكامل)
            refund = refund_payment(transaction.payment_intent_id, float(transaction.amount))
            if refund['success']:
                transaction.refund()
                db.session.commit()
                logger.info(f"Refunded {transaction.amount} for transaction {transaction_id}")
            else:
                logger.error(f"Refund failed for {transaction_id}: {refund.get('error')}")
            return {'success': False, 'error': 'Wallet not found'}

        # إعداد بيانات إضافية حسب الشبكة
        extra_data = {}
        if wallet.network.lower() == 'wise':
            extra_data = {
                'bank_details': wallet.bank_details,
                'name': wallet.account_holder or transaction.recipient_name
            }

        try:
            # ✅ استخدام transaction.amount (المبلغ الكامل) بدلاً من net_amount
            payout_result = dispatch_payout(
                network=wallet.network,
                amount=transaction.amount,  # ✅ المبلغ كاملاً
                recipient_account=wallet.account_number,
                currency=wallet.currency,
                reference_id=transaction.payment_intent_id,
                extra_data=extra_data
            )
        except Exception as e:
            logger.exception(f"Payout dispatch error: {e}")
            payout_result = {'success': False, 'error': str(e)}

        # تسجيل محاولة الصرف
        payout_log = PayoutLog(
            transaction_id=transaction.id,
            network=wallet.network,
            recipient_account_hash=wallet.account_number_hash,
            amount=transaction.amount,  # ✅ المبلغ كاملاً
            currency=wallet.currency,
            status='success' if payout_result.get('success') else 'failed',
            external_reference=payout_result.get('payout_id'),
            response_data=str(payout_result)
        )
        db.session.add(payout_log)
        db.session.commit()

        if payout_result.get('success'):
            transaction.complete(payout_result.get('payout_id'), wallet.network)
            db.session.commit()
            logger.info(f"✅ Payout completed for transaction {transaction_id}")
        else:
            transaction.fail(payout_result.get('error', 'فشل الصرف'))
            db.session.commit()
            # استرداد المبلغ (المبلغ الكامل)
            refund = refund_payment(transaction.payment_intent_id, float(transaction.amount))
            if refund['success']:
                transaction.refund()
                db.session.commit()
                logger.info(f"Refunded {transaction.amount} for transaction {transaction_id}")
            else:
                logger.error(f"Refund failed for {transaction_id}: {refund.get('error')}")

        return payout_result
