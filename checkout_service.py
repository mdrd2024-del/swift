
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

class CheckoutService:
    """خدمة التكامل مع Checkout.com"""

    def __init__(self):
        self.secret_key = current_app.config.get('CHECKOUT_SECRET_KEY')
        self.public_key = current_app.config.get('CHECKOUT_PUBLIC_KEY')
        self.sandbox = current_app.config.get('CHECKOUT_SANDBOX', True)
        self.webhook_key = current_app.config.get('CHECKOUT_WEBHOOK_KEY')
        
        if self.sandbox:
            self.base_url = "https://api.sandbox.checkout.com"
        else:
            self.base_url = "https://api.checkout.com"

    def _get_headers(self) -> Dict[str, str]:
        return {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {self.secret_key}',
            'Accept': 'application/json'
        }

    def get_payment_methods(self) -> Dict[str, Any]:
        """الحصول على طرق الدفع المتاحة"""
        try:
            response = requests.get(
                f"{self.base_url}/payment-methods",
                headers=self._get_headers(),
                timeout=30
            )
            response.raise_for_status()
            data = response.json()

            return {
                'success': True,
                'payment_methods': data.get('payment_methods', [])
            }

        except Exception as e:
            logger.error(f"Checkout.com get payment methods error: {e}")
            return {'success': False, 'error': str(e)}

    def create_payment_intent(self, amount: float, currency: str,
                              payment_method: Dict[str, Any],
                              customer_data: Dict[str, Any],
                              return_url: Optional[str] = None) -> Dict[str, Any]:
        """إنشاء عملية دفع عبر Checkout.com"""
        try:
            if amount <= 0:
                return {'success': False, 'error': 'المبلغ يجب أن يكون أكبر من صفر'}

            payload = {
                "amount": int(amount * 100),
                "currency": currency.upper(),
                "payment_method": payment_method,
                "reference": f"TXN_{datetime.utcnow().timestamp()}",
                "customer": {
                    "email": customer_data.get('email', ''),
                    "name": customer_data.get('full_name', '')
                },
                "billing_descriptor": {
                    "name": "Money Transfer"
                },
                "3ds": {
                    "enabled": True
                },
                "success_url": return_url or f"{current_app.config.get('BASE_URL')}/payment/success",
                "failure_url": return_url or f"{current_app.config.get('BASE_URL')}/payment/failure",
                "metadata": {
                    "transaction_type": "payout"
                }
            }

            if payment_method.get('card'):
                payload["payment_source"] = {
                    "type": "card",
                    "number": payment_method['card'].get('number'),
                    "expiry_month": payment_method['card'].get('expiry_month'),
                    "expiry_year": payment_method['card'].get('expiry_year'),
                    "cvv": payment_method['card'].get('cvv'),
                    "stored": False
                }

            response = requests.post(
                f"{self.base_url}/payments",
                json=payload,
                headers=self._get_headers(),
                timeout=30
            )
            response.raise_for_status()
            data = response.json()

            status = data.get('status', '')
            
            if status in ['Authorized', 'Captured', 'Pending']:
                return {
                    'success': True,
                    'transaction_id': data.get('id'),
                    'status': status.lower(),
                    'amount': amount,
                    'currency': currency,
                    'requires_action': data.get('next_action') is not None,
                    'next_action': data.get('next_action')
                }
            else:
                return {
                    'success': False,
                    'error': data.get('response_summary', 'فشل الدفع'),
                    'status': status,
                    'error_code': data.get('error_code')
                }

        except requests.exceptions.RequestException as e:
            logger.error(f"Checkout.com request error: {e}")
            return {'success': False, 'error': f'فشل الاتصال: {str(e)}'}
        except Exception as e:
            logger.error(f"Checkout.com payment error: {e}")
            return {'success': False, 'error': str(e)}

    def get_payment_status(self, payment_id: str) -> Dict[str, Any]:
        """الحصول على حالة الدفع"""
        try:
            response = requests.get(
                f"{self.base_url}/payments/{payment_id}",
                headers=self._get_headers(),
                timeout=30
            )
            response.raise_for_status()
            data = response.json()

            return {
                'success': True,
                'status': data.get('status'),
                'amount': data.get('amount'),
                'currency': data.get('currency'),
                'payment_method': data.get('payment_method'),
                'customer': data.get('customer')
            }

        except Exception as e:
            logger.error(f"Checkout.com get payment status error: {e}")
            return {'success': False, 'error': str(e)}

    def refund_payment(self, payment_id: str, amount: Optional[float] = None) -> Dict[str, Any]:
        """استرداد مبلغ"""
        try:
            payload = {
                "amount": int(amount * 100) if amount else 0,
                "reference": f"REFUND_{datetime.utcnow().timestamp()}"
            }

            response = requests.post(
                f"{self.base_url}/payments/{payment_id}/refunds",
                json=payload,
                headers=self._get_headers(),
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
            logger.error(f"Checkout.com refund error: {e}")
            return {'success': False, 'error': str(e)}

    def verify_webhook(self, payload: Dict[str, Any], signature: str) -> bool:
        """التحقق من توقيع Webhook"""
        try:
            if not self.webhook_key:
                return True
            
            # الحصول على البيانات للتوقيع
            # Checkout.com يرسل التوقيع في header 'Checkout-Signature'
            # أو في body كحقل 'signature'
            if isinstance(payload, dict):
                # إذا كان payload يحتوي على 'data' نأخذه للتوقيع
                message = payload.get('data', '')
                if isinstance(message, dict):
                    message = json.dumps(message, sort_keys=True)
                elif not isinstance(message, str):
                    message = json.dumps(message)
            else:
                message = json.dumps(payload, sort_keys=True)
            
            # حساب التوقيع المتوقع
            expected = hmac.new(
                self.webhook_key.encode(),
                message.encode('utf-8'),
                hashlib.sha256
            ).hexdigest()
            
            return hmac.compare_digest(expected, signature)
        except Exception as e:
            logger.error(f"Checkout.com webhook verification error: {e}")
            return False

def create_checkout_payout(amount: float, currency: str,
                           payment_method: Dict, customer: Dict) -> Dict:
    """دالة مساعدة للاستخدام السريع"""
    service = CheckoutService()
    return service.create_payment_intent(amount, currency, payment_method, customer)
