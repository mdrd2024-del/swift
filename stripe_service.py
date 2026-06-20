import stripe
from Transaction.config import Config

stripe.api_key = Config.STRIPE_SECRET_KEY

def create_payment_intent(amount_usd, customer_email, payment_method_id=None, metadata=None):
    """إنشاء PaymentIntent"""
    try:
        params = {
            'amount': int(amount_usd * 100),
            'currency': 'usd',
            'customer_email': customer_email,
            'confirmation_method': 'manual',
            'confirm': False,
            'metadata': metadata or {},
            'return_url': Config.BASE_URL + '/transfer/payment-callback'
        }
        if payment_method_id:
            params['payment_method'] = payment_method_id
        intent = stripe.PaymentIntent.create(**params)
        return {'success': True, 'intent': intent}
    except stripe.error.StripeError as e:
        return {'success': False, 'error': str(e)}

def confirm_payment_intent(intent_id, payment_method_id=None, return_url=None):
    """تأكيد PaymentIntent"""
    try:
        params = {}
        if payment_method_id:
            params['payment_method'] = payment_method_id
        if return_url:
            params['return_url'] = return_url
        intent = stripe.PaymentIntent.confirm(intent_id, **params)
        return {'success': True, 'intent': intent}
    except stripe.error.StripeError as e:
        return {'success': False, 'error': str(e)}

def retrieve_payment_intent(intent_id):
    """استرجاع PaymentIntent"""
    try:
        intent = stripe.PaymentIntent.retrieve(intent_id)
        return {'success': True, 'intent': intent}
    except stripe.error.StripeError as e:
        return {'success': False, 'error': str(e)}

def create_payment_method(card_details, billing_details):
    """إنشاء PaymentMethod من بيانات البطاقة"""
    try:
        payment_method = stripe.PaymentMethod.create(
            type='card',
            card=card_details,
            billing_details=billing_details
        )
        return {'success': True, 'payment_method': payment_method}
    except stripe.error.StripeError as e:
        return {'success': False, 'error': str(e)}

def charge_card(card_number, expiry, cvv, amount, full_name, email, phone, zip_code, recipient_account):
    """
    دالة مبسطة لخصم المبلغ من البطاقة (تستخدم للمعالجة المباشرة)
    تعيد dict يحتوي على success, payment_intent_id, requires_action, next_action_url, error
    """
    try:
        # تحليل تاريخ الانتهاء
        exp_month, exp_year = expiry.split('/')
        exp_year = int(exp_year)
        exp_month = int(exp_month)
        # إضافة 2000 إذا كانت السنة مكونة من رقمين
        if exp_year < 100:
            exp_year += 2000

        # إنشاء PaymentMethod
        pm_result = create_payment_method(
            card_details={
                'number': card_number.replace(' ', ''),
                'exp_month': exp_month,
                'exp_year': exp_year,
                'cvc': cvv
            },
            billing_details={
                'name': full_name,
                'email': email,
                'phone': phone,
                'address': {'postal_code': zip_code or ''}
            }
        )
        if not pm_result['success']:
            return {'success': False, 'error': pm_result['error']}

        payment_method = pm_result['payment_method']

        # إنشاء PaymentIntent
        intent_result = create_payment_intent(
            amount_usd=amount,
            customer_email=email,
            payment_method_id=payment_method.id,
            metadata={'recipient': recipient_account}
        )
        if not intent_result['success']:
            return {'success': False, 'error': intent_result['error']}

        intent = intent_result['intent']

        # تأكيد الدفع
        confirm_result = confirm_payment_intent(
            intent.id,
            payment_method_id=payment_method.id,
            return_url=Config.BASE_URL + '/transfer/payment-callback'
        )
        if not confirm_result['success']:
            return {'success': False, 'error': confirm_result['error']}

        intent = confirm_result['intent']

        if intent.status == 'succeeded':
            return {
                'success': True,
                'payment_intent_id': intent.id,
                'requires_action': False
            }
        elif intent.status == 'requires_action':
            return {
                'success': True,
                'payment_intent_id': intent.id,
                'requires_action': True,
                'next_action_url': intent.next_action.redirect_to_url.url
            }
        else:
            return {'success': False, 'error': f'حالة غير متوقعة: {intent.status}'}

    except stripe.error.CardError as e:
        return {'success': False, 'error': e.user_message}
    except Exception as e:
        return {'success': False, 'error': str(e)}

def refund_payment(payment_intent_id, amount=None):
    """
    استرداد مبلغ من عملية دفع سابقة
    """
    try:
        if amount:
            stripe.Refund.create(
                payment_intent=payment_intent_id,
                amount=int(amount * 100)  # تحويل إلى سنتات
            )
        else:
            stripe.Refund.create(payment_intent=payment_intent_id)
        return {'success': True}
    except stripe.error.StripeError as e:
        return {'success': False, 'error': str(e)}

def verify_webhook_signature(payload, sig_header):
    """التحقق من توقيع Webhook من Stripe"""
    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, Config.STRIPE_WEBHOOK_SECRET
        )
        return event
    except (ValueError, stripe.error.SignatureVerificationError):
        return None
