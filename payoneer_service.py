import requests
import base64
import logging
from Transaction.config import Config

logger = logging.getLogger(__name__)

class PayoneerService:
    def __init__(self):
        self.partner = Config.PAYONEER_PARTNER_ID
        self.user = Config.PAYONEER_API_USER
        self.pwd = Config.PAYONEER_API_PASSWORD
        self.base = Config.PAYONEER_BASE_URL
        self.auth = base64.b64encode(f"{self.user}:{self.pwd}".encode()).decode()

    def get_token(self):
        url = f"{self.base}/oauth/token"
        headers = {'Authorization': f'Basic {self.auth}', 'Content-Type': 'application/x-www-form-urlencoded'}
        data = {'grant_type': 'client_credentials', 'scope': 'read write'}
        resp = requests.post(url, headers=headers, data=data)
        resp.raise_for_status()
        return resp.json()['access_token']

    def create_payout(self, recipient_email, amount, currency):
        token = self.get_token()
        url = f"{self.base}/v1/programs/{self.partner}/payouts"
        headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}
        payload = {
            "payee": {"email": recipient_email},
            "amount": amount,
            "currency": currency,
            "description": "Payout"
        }
        resp = requests.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        return resp.json()

    def send_payout(self, amount, currency, recipient_email):
        try:
            result = self.create_payout(recipient_email, amount, currency)
            return {'success': True, 'payout_id': result.get('id')}
        except Exception as e:
            logger.error(f"Payoneer payout error: {e}")
            return {'success': False, 'error': str(e)}

def send_via_payoneer(amount, currency, recipient_email):
    ps = PayoneerService()
    return ps.send_payout(amount, currency, recipient_email)
