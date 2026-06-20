"""
خدمة Authorize.Net للدفع والتحويلات
تدعم: Visa, MasterCard, American Express, Discover, JCB
"""

import requests
import json
import logging
from typing import Dict, Any, Optional
from flask import current_app
from datetime import datetime
import hashlib
import hmac
import base64

logger = logging.getLogger(__name__)

class AuthorizeNetService:
    """خدمة التكامل مع Authorize.Net"""

    def __init__(self):
        self.api_login_id = current_app.config.get('AUTHORIZE_API_LOGIN_ID')
        self.transaction_key = current_app.config.get('AUTHORIZE_TRANSACTION_KEY')
        self.sandbox = current_app.config.get('AUTHORIZE_SANDBOX', True)
        self.public_client_key = current_app.config.get('AUTHORIZE_PUBLIC_CLIENT_KEY')
        
        if self.sandbox:
            self.base_url = "https://apitest.authorize.net/xml/v1/request.api"
            self.rest_url = "https://apitest.authorize.net/rest/v1"
        else:
            self.base_url = "https://api.authorize.net/xml/v1/request.api"
            self.rest_url = "https://api.authorize.net/rest/v1"

    def _get_headers(self) -> Dict[str, str]:
        return {
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }

    def get_client_token(self) -> Dict[str, Any]:
        """الحصول على Client Token للدفع عبر JS SDK"""
        try:
            return {
                'success': True,
                'client_key': self.public_client_key,
                'login_id': self.api_login_id
            }
        except Exception as e:
            logger.error(f"Authorize.Net client token error: {e}")
            return {'success': False, 'error': str(e)}

    def create_payment_intent(self, amount: float, currency: str,
                              card_data: Dict[str, Any],
                              customer_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        إنشاء طلب دفع عبر Authorize.Net
        """
        try:
            # تحويل تاريخ الانتهاء من MM/YY إلى YYYY-MM
            expiry = card_data.get('expiry', '').replace('/', '-')
            if len(expiry) == 5:  # MM/YY
                month, year = expiry.split('-')
                expiry = f"20{year}-{month}"

            payload = {
                "createTransactionRequest": {
                    "merchantAuthentication": {
                        "name": self.api_login_id,
                        "transactionKey": self.transaction_key
                    },
                    "transactionRequest": {
                        "transactionType": "authCaptureTransaction",
                        "amount": str(amount),
                        "currencyCode": currency.upper(),
                        "payment": {
                            "creditCard": {
                                "cardNumber": card_data.get('number').replace(' ', '').replace('-', ''),
                                "expirationDate": expiry,
                                "cardCode": card_data.get('cvv')
                            }
                        },
                        "customer": {
                            "id": customer_data.get('customer_id', f"cust_{datetime.utcnow().timestamp()}"),
                            "email": customer_data.get('email')
                        },
                        "billTo": {
                            "firstName": customer_data.get('first_name', ''),
                            "lastName": customer_data.get('last_name', ''),
                            "address": customer_data.get('address', ''),
                            "city": customer_data.get('city', ''),
                            "state": customer_data.get('state', ''),
                            "zip": customer_data.get('zip', ''),
                            "country": customer_data.get('country', 'US')
                        },
                        "transactionSettings": [
                            {
                                "settingName": "allowPartialAuth",
                                "settingValue": "false"
                            }
                        ]
                    }
                }
            }

            response = requests.post(
                self.base_url,
                json=payload,
                headers=self._get_headers(),
                timeout=30
            )
            response.raise_for_status()
            data = response.json()

            if data.get('transactionResponse', {}).get('responseCode') == '1':
                return {
                    'success': True,
                    'transaction_id': data['transactionResponse']['transId'],
                    'auth_code': data['transactionResponse'].get('authCode'),
                    'status': 'succeeded',
                    'amount': amount,
                    'currency': currency
                }
            else:
                error = data.get('transactionResponse', {}).get('errors', [{}])[0]
                return {
                    'success': False,
                    'error': error.get('errorText', 'فشل الدفع'),
                    'error_code': error.get('errorCode'),
                    'status': 'failed'
                }

        except requests.exceptions.RequestException as e:
            logger.error(f"Authorize.Net request error: {e}")
            return {'success': False, 'error': f'فشل الاتصال: {str(e)}'}
        except Exception as e:
            logger.error(f"Authorize.Net payment error: {e}")
            return {'success': False, 'error': str(e)}

    def refund_payment(self, transaction_id: str, amount: Optional[float] = None) -> Dict[str, Any]:
        """استرداد مبلغ من عملية سابقة"""
        try:
            payload = {
                "createTransactionRequest": {
                    "merchantAuthentication": {
                        "name": self.api_login_id,
                        "transactionKey": self.transaction_key
                    },
                    "transactionRequest": {
                        "transactionType": "refundTransaction",
                        "amount": str(amount) if amount else "0",
                        "refTransId": transaction_id
                    }
                }
            }

            response = requests.post(
                self.base_url,
                json=payload,
                headers=self._get_headers(),
                timeout=30
            )
            response.raise_for_status()
            data = response.json()

            if data.get('transactionResponse', {}).get('responseCode') == '1':
                return {
                    'success': True,
                    'refund_id': data['transactionResponse']['transId'],
                    'status': 'refunded'
                }
            else:
                return {'success': False, 'error': 'فشل الاسترداد'}

        except Exception as e:
            logger.error(f"Authorize.Net refund error: {e}")
            return {'success': False, 'error': str(e)}

    def verify_webhook(self, payload: Dict[str, Any], signature: str) -> bool:
        """التحقق من توقيع Webhook"""
        try:
            webhook_key = current_app.config.get('AUTHORIZE_WEBHOOK_KEY')
            if not webhook_key:
                return True
            
            message = json.dumps(payload, sort_keys=True)
            expected = hmac.new(
                webhook_key.encode(),
                message.encode(),
                hashlib.sha256
            ).hexdigest()
            
            return hmac.compare_digest(expected, signature)
        except Exception as e:
            logger.error(f"Webhook verification error: {e}")
            return False

def create_authorize_payout(amount: float, currency: str, 
                            card_data: Dict, customer: Dict) -> Dict:
    """دالة مساعدة للاستخدام السريع"""
    service = AuthorizeNetService()
    return service.create_payment_intent(amount, currency, card_data, customer)
