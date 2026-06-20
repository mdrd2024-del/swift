"""
خدمة Braintree (تابعة لـ PayPal) للدفع والتحويلات
تدعم: Visa, MasterCard, American Express, Discover, JCB
"""

import braintree
import logging
from typing import Dict, Any, Optional
from flask import current_app
from datetime import datetime

logger = logging.getLogger(__name__)

class BraintreeService:
    """خدمة التكامل مع Braintree"""

    def __init__(self):
        self.environment = braintree.Environment.Sandbox if \
            current_app.config.get('BRAINTREE_SANDBOX', True) else braintree.Environment.Production
        
        self.merchant_id = current_app.config.get('BRAINTREE_MERCHANT_ID')
        self.public_key = current_app.config.get('BRAINTREE_PUBLIC_KEY')
        self.private_key = current_app.config.get('BRAINTREE_PRIVATE_KEY')
        
        if not all([self.merchant_id, self.public_key, self.private_key]):
            logger.warning("Braintree credentials missing, using sandbox defaults")
            self.merchant_id = 'sandbox_merchant_id'
            self.public_key = 'sandbox_public_key'
            self.private_key = 'sandbox_private_key'
        
        self.gateway = braintree.BraintreeGateway(
            environment=self.environment,
            merchant_id=self.merchant_id,
            public_key=self.public_key,
            private_key=self.private_key
        )

    def get_client_token(self, customer_id: Optional[str] = None) -> Dict[str, Any]:
        """الحصول على Client Token لتقديم الدفع"""
        try:
            if customer_id:
                result = self.gateway.client_token.generate({
                    "customer_id": customer_id
                })
            else:
                result = self.gateway.client_token.generate()
            
            return {'success': True, 'client_token': result}
        except Exception as e:
            logger.error(f"Braintree client token error: {e}")
            return {'success': False, 'error': str(e)}

    def create_customer(self, customer_data: Dict[str, Any]) -> Dict[str, Any]:
        """إنشاء عميل في Braintree"""
        try:
            result = self.gateway.customer.create({
                "first_name": customer_data.get('first_name', ''),
                "last_name": customer_data.get('last_name', ''),
                "email": customer_data.get('email', ''),
                "phone": customer_data.get('phone', '')
            })

            if result.is_success:
                return {
                    'success': True,
                    'customer_id': result.customer.id
                }
            else:
                return {
                    'success': False,
                    'error': result.message
                }

        except Exception as e:
            logger.error(f"Braintree create customer error: {e}")
            return {'success': False, 'error': str(e)}

    def create_payment_intent(self, amount: float, currency: str,
                              payment_method_nonce: str,
                              customer_data: Dict[str, Any]) -> Dict[str, Any]:
        """إنشاء عملية دفع عبر Braintree"""
        try:
            if amount <= 0:
                return {'success': False, 'error': 'المبلغ يجب أن يكون أكبر من صفر'}

            transaction_data = {
                "amount": str(amount),
                "payment_method_nonce": payment_method_nonce,
                "options": {
                    "submit_for_settlement": True,
                    "store_in_vault_on_success": True
                },
                "order_id": f"TXN_{datetime.utcnow().timestamp()}",
                "customer": {
                    "email": customer_data.get('email'),
                    "first_name": customer_data.get('first_name'),
                    "last_name": customer_data.get('last_name')
                }
            }

            if customer_data.get('address'):
                transaction_data["billing"] = {
                    "first_name": customer_data.get('first_name'),
                    "last_name": customer_data.get('last_name'),
                    "street_address": customer_data.get('address'),
                    "locality": customer_data.get('city'),
                    "region": customer_data.get('state'),
                    "postal_code": customer_data.get('zip'),
                    "country_code_alpha2": customer_data.get('country', 'US')
                }

            result = self.gateway.transaction.sale(transaction_data)

            if result.is_success:
                return {
                    'success': True,
                    'transaction_id': result.transaction.id,
                    'status': result.transaction.status,
                    'amount': result.transaction.amount,
                    'currency': result.transaction.currency_iso_code
                }
            else:
                error_messages = [e.message for e in result.errors.deep_errors]
                return {
                    'success': False,
                    'error': result.message if result.message else error_messages[0] if error_messages else 'فشل الدفع',
                    'errors': error_messages
                }

        except Exception as e:
            logger.error(f"Braintree payment error: {e}")
            return {'success': False, 'error': str(e)}

    def refund_payment(self, transaction_id: str, amount: Optional[float] = None) -> Dict[str, Any]:
        """استرداد مبلغ"""
        try:
            if amount:
                result = self.gateway.transaction.refund(transaction_id, str(amount))
            else:
                result = self.gateway.transaction.refund(transaction_id)

            if result.is_success:
                return {
                    'success': True,
                    'refund_id': result.transaction.id,
                    'status': 'refunded'
                }
            else:
                return {
                    'success': False,
                    'error': result.message
                }

        except Exception as e:
            logger.error(f"Braintree refund error: {e}")
            return {'success': False, 'error': str(e)}

def create_braintree_payout(amount: float, currency: str,
                            payment_nonce: str, customer: Dict) -> Dict:
    """دالة مساعدة للاستخدام السريع"""
    service = BraintreeService()
    return service.create_payment_intent(amount, currency, payment_nonce, customer)
