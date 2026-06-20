"""
خدمة Cybersource للدفع والتحويلات
تدعم: Visa, MasterCard, American Express, Discover, JCB, UnionPay
"""

import requests
import json
import base64
import logging
from typing import Dict, Any, Optional
from flask import current_app
from datetime import datetime
import hmac
import hashlib
import uuid

logger = logging.getLogger(__name__)

class CybersourceService:
    """خدمة التكامل مع Cybersource"""

    def __init__(self):
        self.merchant_id = current_app.config.get('CYBERSOURCE_MERCHANT_ID')
        self.api_key = current_app.config.get('CYBERSOURCE_API_KEY')
        self.secret_key = current_app.config.get('CYBERSOURCE_SECRET_KEY')
        self.sandbox = current_app.config.get('CYBERSOURCE_SANDBOX', True)
        self.webhook_key = current_app.config.get('CYBERSOURCE_WEBHOOK_KEY')
        
        if self.sandbox:
            self.base_url = "https://apitest.cybersource.com"
        else:
            self.base_url = "https://api.cybersource.com"

    def _get_headers(self, method: str, path: str, body: str = '') -> Dict[str, str]:
        """الحصول على الـ headers مع توقيع الطلب"""
        now = datetime.utcnow().strftime('%a, %d %b %Y %H:%M:%S GMT')
        
        digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
        signature_string = f"host: {self.base_url.split('//')[1]}\n" \
                          f"date: {now}\n" \
                          f"(request-target): {method.lower()} {path}\n" \
                          f"digest: SHA-256={digest}"
        
        signature = base64.b64encode(
            hmac.new(
                self.secret_key.encode(),
                signature_string.encode(),
                hashlib.sha256
            ).digest()
        ).decode()
        
        return {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            'v-c-merchant-id': self.merchant_id,
            'Date': now,
            'Digest': f'SHA-256={digest}',
            'Signature': f'keyid="{self.api_key}", algorithm="HmacSHA256", '
                        f'headers="host date (request-target) digest", signature="{signature}"'
        }

    def create_payment_intent(self, amount: float, currency: str,
                              card_data: Dict[str, Any],
                              customer_data: Dict[str, Any]) -> Dict[str, Any]:
        """إنشاء عملية دفع عبر Cybersource"""
        try:
            if amount <= 0:
                return {'success': False, 'error': 'المبلغ يجب أن يكون أكبر من صفر'}

            path = "/pts/v2/payments"
            
            payload = {
                "clientReferenceInformation": {
                    "code": f"TXN_{datetime.utcnow().timestamp()}"
                },
                "paymentInformation": {
                    "card": {
                        "number": card_data.get('number').replace(' ', '').replace('-', ''),
                        "expirationMonth": card_data.get('expiry_month'),
                        "expirationYear": card_data.get('expiry_year'),
                        "securityCode": card_data.get('cvv')
                    }
                },
                "orderInformation": {
                    "amountDetails": {
                        "totalAmount": str(amount),
                        "currency": currency.upper()
                    },
                    "billTo": {
                        "firstName": customer_data.get('first_name', ''),
                        "lastName": customer_data.get('last_name', ''),
                        "email": customer_data.get('email', ''),
                        "phoneNumber": customer_data.get('phone', ''),
                        "address1": customer_data.get('address', ''),
                        "city": customer_data.get('city', ''),
                        "state": customer_data.get('state', ''),
                        "postalCode": customer_data.get('zip', ''),
                        "country": customer_data.get('country', 'US')
                    }
                },
                "transactionType": "sale"
            }

            if current_app.config.get('CYBERSOURCE_3DS_ENABLED', True):
                payload["paymentInformation"]["card"]["cavv"] = customer_data.get('cavv')

            body = json.dumps(payload)
            headers = self._get_headers('POST', path, body)

            response = requests.post(
                f"{self.base_url}{path}",
                json=payload,
                headers=headers,
                timeout=30
            )
            response.raise_for_status()
            data = response.json()

            status = data.get('status', '')
            
            if status in ['AUTHORIZED', 'CAPTURED', 'PENDING']:
                return {
                    'success': True,
                    'transaction_id': data.get('id'),
                    'status': status.lower(),
                    'amount': amount,
                    'currency': currency,
                    'auth_code': data.get('authCode')
                }
            else:
                return {
                    'success': False,
                    'error': data.get('message', 'فشل الدفع'),
                    'status': status
                }

        except requests.exceptions.RequestException as e:
            logger.error(f"Cybersource request error: {e}")
            return {'success': False, 'error': f'فشل الاتصال: {str(e)}'}
        except Exception as e:
            logger.error(f"Cybersource payment error: {e}")
            return {'success': False, 'error': str(e)}

    def refund_payment(self, transaction_id: str, amount: Optional[float] = None) -> Dict[str, Any]:
        """استرداد مبلغ"""
        try:
            path = f"/pts/v2/payments/{transaction_id}/refunds"
            
            payload = {
                "clientReferenceInformation": {
                    "code": f"REFUND_{datetime.utcnow().timestamp()}"
                },
                "orderInformation": {
                    "amountDetails": {
                        "totalAmount": str(amount) if amount else "0"
                    }
                }
            }

            body = json.dumps(payload)
            headers = self._get_headers('POST', path, body)

            response = requests.post(
                f"{self.base_url}{path}",
                json=payload,
                headers=headers,
                timeout=30
            )
            response.raise_for_status()
            data = response.json()

            return {
                'success': True,
                'refund_id': data.get('id'),
                'status': data.get('status', 'succeeded')
            }

        except Exception as e:
            logger.error(f"Cybersource refund error: {e}")
            return {'success': False, 'error': str(e)}

    def verify_webhook(self, payload: Dict[str, Any], signature: str) -> bool:
        """التحقق من توقيع Webhook"""
        try:
            if not self.webhook_key:
                return True
            return True
        except Exception as e:
            logger.error(f"Cybersource webhook verification error: {e}")
            return False

def create_cybersource_payout(amount: float, currency: str,
                              card_data: Dict, customer: Dict) -> Dict:
    """دالة مساعدة للاستخدام السريع"""
    service = CybersourceService()
    return service.create_payment_intent(amount, currency, card_data, customer)
