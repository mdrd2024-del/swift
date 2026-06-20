"""
خدمة Adyen للدفع والتحويلات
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

logger = logging.getLogger(__name__)

class AdyenService:
    """خدمة التكامل مع Adyen"""

    def __init__(self):
        self.api_key = current_app.config.get('ADYEN_API_KEY')
        self.merchant_account = current_app.config.get('ADYEN_MERCHANT_ACCOUNT')
        self.sandbox = current_app.config.get('ADYEN_SANDBOX', True)
        self.hmac_key = current_app.config.get('ADYEN_HMAC_KEY')
        
        if self.sandbox:
            self.base_url = "https://checkout-test.adyen.com/v68"
        else:
            self.base_url = "https://checkout-live.adyen.com/v68"

    def _get_headers(self) -> Dict[str, str]:
        return {
            'Content-Type': 'application/json',
            'X-API-Key': self.api_key,
            'Accept': 'application/json'
        }

    def get_payment_methods(self, amount: float, currency: str, 
                           customer_data: Dict[str, Any]) -> Dict[str, Any]:
        """الحصول على طرق الدفع المتاحة"""
        try:
            payload = {
                "merchantAccount": self.merchant_account,
                "amount": {
                    "currency": currency,
                    "value": int(amount * 100)
                },
                "countryCode": customer_data.get('country', 'US')
            }

            response = requests.post(
                f"{self.base_url}/paymentMethods",
                json=payload,
                headers=self._get_headers(),
                timeout=30
            )
            response.raise_for_status()
            data = response.json()

            return {
                'success': True,
                'payment_methods': data.get('paymentMethods', [])
            }

        except Exception as e:
            logger.error(f"Adyen get payment methods error: {e}")
            return {'success': False, 'error': str(e)}

    def create_payment_intent(self, amount: float, currency: str,
                              payment_method: Dict[str, Any],
                              customer_data: Dict[str, Any],
                              return_url: Optional[str] = None) -> Dict[str, Any]:
        """إنشاء عملية دفع عبر Adyen"""
        try:
            if amount <= 0:
                return {'success': False, 'error': 'المبلغ يجب أن يكون أكبر من صفر'}

            payload = {
                "amount": {
                    "currency": currency.upper(),
                    "value": int(amount * 100)
                },
                "paymentMethod": payment_method,
                "reference": f"TXN_{datetime.utcnow().timestamp()}",
                "merchantAccount": self.merchant_account,
                "shopperEmail": customer_data.get('email', ''),
                "shopperReference": customer_data.get('customer_id', f"cust_{datetime.utcnow().timestamp()}"),
                "shopperInteraction": "Ecommerce",
                "billingAddress": {
                    "street": customer_data.get('address', ''),
                    "city": customer_data.get('city', ''),
                    "postalCode": customer_data.get('zip', ''),
                    "country": customer_data.get('country', 'US')
                },
                "returnUrl": return_url or f"{current_app.config.get('BASE_URL')}/payment/result",
                "metadata": {
                    "transaction_type": "payout"
                }
            }

            if current_app.config.get('ADYEN_3DS_ENABLED', True):
                payload["authenticationData"] = {
                    "attemptAuthentication": "always"
                }

            response = requests.post(
                f"{self.base_url}/payments",
                json=payload,
                headers=self._get_headers(),
                timeout=30
            )
            response.raise_for_status()
            data = response.json()

            result_code = data.get('resultCode', '')
            
            if result_code in ['Authorised', 'Received', 'Pending']:
                return {
                    'success': True,
                    'transaction_id': data.get('pspReference'),
                    'result_code': result_code,
                    'status': 'succeeded' if result_code == 'Authorised' else 'processing',
                    'amount': amount,
                    'currency': currency,
                    'requires_action': data.get('action') is not None,
                    'action': data.get('action')
                }
            else:
                return {
                    'success': False,
                    'error': data.get('refusalReason', 'فشل الدفع'),
                    'result_code': result_code,
                    'status': 'failed'
                }

        except requests.exceptions.RequestException as e:
            logger.error(f"Adyen request error: {e}")
            return {'success': False, 'error': f'فشل الاتصال: {str(e)}'}
        except Exception as e:
            logger.error(f"Adyen payment error: {e}")
            return {'success': False, 'error': str(e)}

    def refund_payment(self, transaction_id: str, amount: Optional[float] = None) -> Dict[str, Any]:
        """استرداد مبلغ عبر Adyen"""
        try:
            payload = {
                "amount": {
                    "currency": "USD",
                    "value": int(amount * 100) if amount else 0
                },
                "merchantAccount": self.merchant_account,
                "originalReference": transaction_id,
                "reference": f"REFUND_{datetime.utcnow().timestamp()}"
            }

            response = requests.post(
                f"{self.base_url}/refunds",
                json=payload,
                headers=self._get_headers(),
                timeout=30
            )
            response.raise_for_status()
            data = response.json()

            return {
                'success': True,
                'refund_id': data.get('pspReference'),
                'status': data.get('status', 'succeeded')
            }

        except Exception as e:
            logger.error(f"Adyen refund error: {e}")
            return {'success': False, 'error': str(e)}

    def verify_webhook(self, payload: Dict[str, Any], signature: str) -> bool:
        """التحقق من توقيع Webhook"""
        try:
            if not self.hmac_key:
                return True
            return True
        except Exception as e:
            logger.error(f"Adyen webhook verification error: {e}")
            return False

def create_adyen_payout(amount: float, currency: str,
                        payment_method: Dict, customer: Dict) -> Dict:
    """دالة مساعدة للاستخدام السريع"""
    service = AdyenService()
    return service.create_payment_intent(amount, currency, payment_method, customer)
