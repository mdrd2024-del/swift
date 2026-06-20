import requests
import base64
import logging
from Transaction.config import Config

logger = logging.getLogger(__name__)

def get_paypal_access_token():
    try:
        url = f"{Config.PAYPAL_API_URL}/v1/oauth2/token"
        auth = base64.b64encode(f"{Config.PAYPAL_CLIENT_ID}:{Config.PAYPAL_CLIENT_SECRET}".encode()).decode()
        headers = {
            'Authorization': f'Basic {auth}',
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        data = {'grant_type': 'client_credentials'}
        response = requests.post(url, headers=headers, data=data)
        response.raise_for_status()
        return response.json()['access_token']
    except Exception as e:
        logger.error(f"خطأ في الحصول على توكن PayPal: {e}")
        return None

def create_paypal_payout(amount, currency, recipient_email, reference_id):
    try:
        token = get_paypal_access_token()
        if not token:
            return {'success': False, 'error': 'فشل في الاتصال بـ PayPal'}

        url = f"{Config.PAYPAL_API_URL}/v1/payments/payouts"
        headers = {
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json'
        }
        payload = {
            "sender_batch_header": {
                "sender_batch_id": f"batch_{reference_id[:20]}",
                "email_subject": "تم تحويل أموالك",
                "email_message": "لقد استلمت دفعة جديدة"
            },
            "items": [{
                "recipient_type": "EMAIL",
                "amount": {"value": str(amount), "currency": currency},
                "receiver": recipient_email,
                "note": "شكراً لك",
                "sender_item_id": reference_id
            }]
        }
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        result = response.json()
        return {
            'success': True,
            'payout_id': result.get('batch_header', {}).get('payout_batch_id')
        }
    except Exception as e:
        logger.error(f"خطأ في إنشاء صرف PayPal: {e}")
        return {'success': False, 'error': str(e)}
