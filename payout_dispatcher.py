"""
محور توزيع التحويلات مع دعم جميع المزودين
"""

import logging
from flask import current_app
from typing import Dict, Any, Optional

from services.binance_service import create_binance_payout
from services.paypal_service import create_paypal_payout
from services.wise_service import send_via_wise
from services.payoneer_service import send_via_payoneer
from services.crypto_service import CryptoService
from services.stripe_service import charge_card
from services.authorize_service import create_authorize_payout
from services.braintree_service import create_braintree_payout
from services.adyen_service import create_adyen_payout
from services.checkout_service import create_checkout_payout
from services.cybersource_service import create_cybersource_payout
from utils.validators import validate_crypto_address

logger = logging.getLogger(__name__)

# شبكات البطاقات
CARD_NETWORKS = ['visa', 'mastercard', 'amex', 'american_express', 
                 'discover', 'jcb', 'unionpay']

# شبكات المزودين
PROVIDER_NETWORKS = {
    'stripe': ['visa', 'mastercard', 'amex', 'discover', 'jcb', 'unionpay'],
    'authorize': ['visa', 'mastercard', 'amex', 'discover', 'jcb'],
    'braintree': ['visa', 'mastercard', 'amex', 'discover', 'jcb'],
    'adyen': ['visa', 'mastercard', 'amex', 'discover', 'jcb', 'unionpay'],
    'checkout': ['visa', 'mastercard', 'amex', 'discover', 'jcb', 'unionpay'],
    'cybersource': ['visa', 'mastercard', 'amex', 'discover', 'jcb', 'unionpay']
}

def dispatch_payout(network: str, amount: float, recipient_account: str,
                    currency: str, reference_id: str, 
                    extra_data: Optional[Dict] = None) -> Dict[str, Any]:
    """
    توزيع التحويل للمزود المناسب حسب الشبكة
    """
    net = network.lower()
    extra_data = extra_data or {}

    # 1. التحقق من صحة العناوين للعملات المشفرة
    if net in ['trc20', 'erc20', 'bep20', 'bitcoin', 'solana']:
        if not validate_crypto_address(recipient_account, net):
            return {
                'success': False, 
                'error': f'عنوان {net} غير صالح',
                'code': 'INVALID_ADDRESS'
            }

    # 2. معالجة شبكات المزودين الحالية
    if net in ['binance', 'binance_pay']:
        return create_binance_payout(float(amount), currency, recipient_account, reference_id)
    
    elif net == 'paypal':
        return create_paypal_payout(float(amount), currency, recipient_account, reference_id)
    
    elif net == 'wise':
        if not extra_data or 'bank_details' not in extra_data:
            return {
                'success': False, 
                'error': 'بيانات البنك مطلوبة لـ Wise',
                'code': 'BANK_DETAILS_REQUIRED'
            }
        return send_via_wise(
            float(amount), currency, recipient_account,
            extra_data.get('name', ''), extra_data['bank_details']
        )
    
    elif net == 'payoneer':
        return send_via_payoneer(float(amount), currency, recipient_account)

    # 3. معالجة العملات المشفرة
    elif net in ['trc20', 'erc20', 'bep20', 'bitcoin', 'solana']:
        cs = CryptoService()
        return cs.send_crypto_payout(net, recipient_account, float(amount))

    # 4. معالجة شبكات البطاقات عبر مزودي الدفع
    elif net in CARD_NETWORKS:
        return _dispatch_card_payment(net, amount, currency, 
                                      recipient_account, reference_id, extra_data)

    else:
        return {
            'success': False,
            'error': f'شبكة {network} غير مدعومة',
            'code': 'UNSUPPORTED_NETWORK'
        }

def _dispatch_card_payment(network: str, amount: float, currency: str,
                          recipient_account: str, reference_id: str,
                          extra_data: Dict) -> Dict[str, Any]:
    """
    توزيع مدفوعات البطاقات على مزودي الدفع المتاحين
    """
    card_data = extra_data.get('card_data', {})
    customer_data = extra_data.get('customer_data', {})
    
    if not card_data or not customer_data:
        return {
            'success': False,
            'error': 'بيانات البطاقة أو العميل غير مكتملة',
            'code': 'INCOMPLETE_DATA'
        }

    provider = extra_data.get('provider', 'stripe')
    
    try:
        if provider == 'authorize' and network in PROVIDER_NETWORKS.get('authorize', []):
            return create_authorize_payout(amount, currency, card_data, customer_data)
        
        elif provider == 'braintree' and network in PROVIDER_NETWORKS.get('braintree', []):
            payment_nonce = extra_data.get('payment_nonce', '')
            return create_braintree_payout(amount, currency, payment_nonce, customer_data)
        
        elif provider == 'adyen' and network in PROVIDER_NETWORKS.get('adyen', []):
            payment_method = extra_data.get('payment_method', {})
            return create_adyen_payout(amount, currency, payment_method, customer_data)
        
        elif provider == 'checkout' and network in PROVIDER_NETWORKS.get('checkout', []):
            payment_method = extra_data.get('payment_method', {})
            return create_checkout_payout(amount, currency, payment_method, customer_data)
        
        elif provider == 'cybersource' and network in PROVIDER_NETWORKS.get('cybersource', []):
            return create_cybersource_payout(amount, currency, card_data, customer_data)
        
        else:
            # المزود الافتراضي هو Stripe
            return charge_card(
                card_number=card_data.get('number'),
                expiry=card_data.get('expiry'),
                cvv=card_data.get('cvv'),
                amount=float(amount),
                full_name=customer_data.get('full_name', ''),
                email=customer_data.get('email', ''),
                phone=customer_data.get('phone', ''),
                zip_code=customer_data.get('zip', ''),
                recipient_account=recipient_account
            )
    
    except Exception as e:
        logger.error(f"Card payment dispatch error: {e}", exc_info=True)
        return {
            'success': False,
            'error': str(e),
            'code': 'PROCESSING_ERROR'
        }
