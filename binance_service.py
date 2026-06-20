import requests
import time
import hmac
import hashlib
import logging
from Transaction.config import Config

logger = logging.getLogger(__name__)

def create_binance_payout(amount, currency, recipient_email, reference_id):
    """
    إرسال أموال عبر Binance Pay Payout API
    """
    base_url = Config.BINANCE_BASE_URL
    endpoint = "/sapi/v1/payout/apply"
    timestamp = int(time.time() * 1000)
    params = {
        'amount': str(amount),
        'currency': currency,
        'email': recipient_email,
        'timestamp': timestamp
    }
    sorted_params = '&'.join(f"{k}={v}" for k, v in sorted(params.items()))
    signature = hmac.new(
        Config.BINANCE_SECRET_KEY.encode(),
        sorted_params.encode(),
        hashlib.sha256
    ).hexdigest()
    headers = {
        'X-MBX-APIKEY': Config.BINANCE_API_KEY,
        'Content-Type': 'application/json'
    }
    url = f"{base_url}{endpoint}?{sorted_params}&signature={signature}"
    try:
        response = requests.post(url, headers=headers)
        data = response.json()
        if data.get('code') == '00000':
            return {'success': True, 'payout_id': data.get('data', {}).get('payoutId')}
        else:
            return {'success': False, 'error': data.get('message', 'فشل Binance Pay')}
    except Exception as e:
        logger.error(f"Binance payout error: {e}")
        return {'success': False, 'error': str(e)}
