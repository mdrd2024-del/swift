import re
from datetime import datetime
import stripe

def validate_luhn(card_number: str) -> bool:
    """التحقق من صحة رقم البطاقة باستخدام خوارزمية Luhn الحسابية"""
    card_number = re.sub(r'\D', '', card_number)
    if not card_number or len(card_number) < 13 or len(card_number) > 19:
        return False
        
    digits = [int(d) for d in card_number]
    for i in range(len(digits) - 2, -1, -2):
        digits[i] *= 2
        if digits[i] > 9:
            digits[i] -= 9
            
    return sum(digits) % 10 == 0

def verify_card(card_number: str, expiry: str, cvv: str) -> dict:
    """
    التحقق الفعلي من البطاقة وصلاحيتها عبر بوابة Stripe.
    يتضمن التحقق من صيغة وتاريخ انتهاء البطاقة قبل إرسالها لـ Stripe.
    """
    # 1. تنظيف البيانات والتحقق الأولي من الـ CVV ورقم البطاقة
    card_number = re.sub(r'\D', '', card_number)
    cvv = re.sub(r'\D', '', cvv)
    
    if not validate_luhn(card_number):
        return {'success': False, 'error': 'رقم البطاقة غير صالح حسابياً.'}
        
    if len(cvv) not in (3, 4):
        return {'success': False, 'error': 'رمز الأمان (CVV) غير صالح.'}

    # 2. التحقق الحقيقي والمتقدم من تاريخ الانتهاء (صيغة وصلاحية زمنية)
    expiry_match = re.match(r'^(0[1-9]|1[0-2])\/([0-9]{2})$', expiry.strip())
    if not expiry_match:
        return {'success': False, 'error': 'صيغة تاريخ الانتهاء غير صحيحة، يجب أن تكون MM/YY.'}
        
    exp_month = int(expiry_match.group(1))
    # تحويل السنة من خانتين (مثال: 26) إلى 4 خانات (2026)
    exp_year = int(f"20{expiry_match.group(2)}")
    
    # مقارنة التاريخ الحالي مع تاريخ البطاقة لضمان أنها ليست منتهية
    now = datetime.utcnow()
    if exp_year < now.year or (exp_year == now.year and exp_month < now.month):
        return {'success': False, 'error': 'البطاقة منتهية الصلاحية بالفعل.'}

    # 3. إرسال البيانات بشكل حقيقي إلى Stripe لإنشاء PaymentMethod للتحقق
    try:
        payment_method = stripe.PaymentMethod.create(
            type='card',
            card={
                'number': card_number,
                'exp_month': exp_month,
                'exp_year': exp_year,
                'cvc': cvv,
            },
        )
        return {'success': True, 'payment_method': payment_method}
    except stripe.error.CardError as e:
        # أخطاء البطاقة المرفوضة من Stripe (مثل: رصيد غير كافٍ، محظورة، إلخ)
        return {'success': False, 'error': e.user_message}
    except stripe.error.StripeError as e:
        # أخطاء الشبكة أو مفاتيح الربط الخاصة بـ Stripe
        return {'success': False, 'error': 'فشل الاتصال ببوابة الدفع حالياً، يرجى المحاولة لاحقاً.'}
    except Exception as e:
        return {'success': False, 'error': 'حدث خطأ غير متوقع أثناء معالجة البطاقة.'}

# تم نقل get_card_brand إلى services/card_networks.py لتجنب التكرار

def validate_crypto_address(address: str, network: str) -> bool:
    """التحقق من صحة عناوين العملات الرقمية وحسابات الدفع الإلكتروني"""
    if not address:
        return False
        
    network = network.lower().strip()
    address = address.strip()
    
    if network in ('bitcoin', 'btc'):
        return bool(re.match(r'^[13][a-km-zA-HJ-NP-Z1-9]{25,34}$|^bc1[0-9a-zA-Z]{39,59}$', address))
        
    if network in ('erc20', 'bep20', 'ethereum'):
        return bool(re.match(r'^0x[a-fA-F0-9]{40}$', address))
        
    if network in ('trc20', 'tron'):
        return bool(re.match(r'^T[a-zA-Z0-9]{33}$', address))
        
    if network == 'solana':
        return bool(re.match(r'^[1-9A-HJ-NP-Za-km-z]{43,44}$', address))
        
    if network in ('binance', 'binance_pay'):
        # تقبل بريد إلكتروني أو معرف Pay ID الرقمي (مكون من 10 أرقام أو أكثر)
        return bool(re.match(r'^([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}|\d{10,})$', address))
        
    if network == 'paypal':
        return bool(re.match(r'^[^@]+@[^@]+\.[^@]+$', address))
        
    if network == 'wise':
        return len(address) >= 8
        
    if network == 'payoneer':
        if address.startswith('P') and address[1:].isdigit() and len(address) >= 8:
            return True
        return bool(re.match(r'^[^@]+@[^@]+\.[^@]+$', address))
        
    return False
