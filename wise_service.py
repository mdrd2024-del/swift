import requests
import time
import logging
from flask import current_app

logger = logging.getLogger(__name__)

class WiseService:
    def __init__(self):
        self.token = current_app.config['WISE_API_TOKEN']
        self.profile_id = current_app.config['WISE_PROFILE_ID']
        self.base_url = current_app.config['WISE_BASE_URL']
        self.headers = {'Authorization': f'Bearer {self.token}', 'Content-Type': 'application/json'}

    def create_quote(self, source_currency, target_currency, amount):
        url = f"{self.base_url}/v3/profiles/{self.profile_id}/quotes"
        payload = {"sourceCurrency": source_currency, "targetCurrency": target_currency, "sourceAmount": amount}
        resp = requests.post(url, headers=self.headers, json=payload)
        resp.raise_for_status()
        return resp.json()

    def create_recipient(self, name, email, bank_details):
        # التأكد من وجود الحقول المطلوبة
        required = ['currency', 'iban', 'accountNumber']  # حسب متطلبات Wise
        for field in required:
            if field not in bank_details:
                raise ValueError(f"حقل {field} مفقود في bank_details")
        url = f"{self.base_url}/v1/accounts"
        payload = {
            "profile": self.profile_id,
            "accountHolderName": name,
            "currency": bank_details['currency'],
            "type": "bank",
            "details": bank_details
        }
        resp = requests.post(url, headers=self.headers, json=payload)
        resp.raise_for_status()
        return resp.json()

    def create_transfer(self, quote_id, target_account_id, reference):
        url = f"{self.base_url}/v1/transfers"
        payload = {
            "targetAccount": target_account_id,
            "quoteUuid": quote_id,
            "customerTransactionId": reference
        }
        resp = requests.post(url, headers=self.headers, json=payload)
        resp.raise_for_status()
        return resp.json()

    def fund_transfer(self, transfer_id):
        url = f"{self.base_url}/v3/profiles/{self.profile_id}/transfers/{transfer_id}/payments"
        payload = {"type": "BALANCE"}
        resp = requests.post(url, headers=self.headers, json=payload)
        resp.raise_for_status()
        return resp.json()

    def send_payout(self, amount, currency, recipient_email, recipient_name, bank_details):
        try:
            quote = self.create_quote('USD', currency, amount)
            recipient = self.create_recipient(recipient_name, recipient_email, bank_details)
            transfer = self.create_transfer(quote['id'], recipient['id'], f"payout_{int(time.time())}")
            self.fund_transfer(transfer['id'])
            return {'success': True, 'transfer_id': transfer['id'], 'quote_id': quote['id']}
        except Exception as e:
            logger.error(f"Wise payout error: {e}")
            return {'success': False, 'error': str(e)}

def send_via_wise(amount, currency, recipient_email, recipient_name, bank_details):
    ws = WiseService()
    return ws.send_payout(amount, currency, recipient_email, recipient_name, bank_details)
