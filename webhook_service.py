# services/webhook_service.py


import stripe
import json
from flask import jsonify

from Transaction.database import db, User,WebhookLog, Transaction, Wallet, PayoutLog, AuditLog, Balance
from Transaction.config import Config

def process_webhook(provider, payload, headers):
    log = WebhookLog(provider=provider, payload=payload)
    db.session.add(log)
    db.session.commit()
    # أضف معالجة منطقية للـ webhook هنا
    return {'status': 'ok'}


stripe.api_key = Config.STRIPE_SECRET_KEY

def process_stripe_webhook(payload, sig_header):
    try:
        event = stripe.Webhook.construct_event(payload, sig_header, Config.STRIPE_WEBHOOK_SECRET)
    except Exception as e:
        return jsonify({'error': str(e)}), 400
    # تسجيل الحدث
    log = WebhookLog(provider='stripe', event_type=event['type'], payload=event, processed=False)
    db.session.add(log)
    db.session.commit()
    if event['type'] == 'payment_intent.succeeded':
        intent = event['data']['object']
        # البحث عن معاملة معلقة بناءً على payment_intent_id (يمكن تخزينه في session مؤقتاً)
        # هنا يمكن تحديث حالة معاملة الإيداع إذا كانت معلقة
        pass
    elif event['type'] == 'payment_intent.payment_failed':
        pass
    log.processed = True
    db.session.commit()
    return jsonify({'status': 'ok'}), 200
