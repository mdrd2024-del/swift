
import re
import requests
import logging
from typing import Dict, Any, Optional
from decimal import Decimal
from tenacity import retry, stop_after_attempt, wait_fixed, retry_if_exception_type
from flask import current_app

logger = logging.getLogger(__name__)

class WalletVerificationService:
    """خدمة التحقق من المحافظ مع دعم كامل للشبكات"""

    # قائمة الشبكات المدعومة
    SUPPORTED_NETWORKS = {
        'iban': {'name': 'IBAN', 'type': 'bank'},
        'swift': {'name': 'SWIFT', 'type': 'bank'},
        'payoneer': {'name': 'Payoneer', 'type': 'payment'},
        'local': {'name': 'Local Account', 'type': 'bank'},
        'trc20': {'name': 'TRC20', 'type': 'crypto'},
        'erc20': {'name': 'ERC20', 'type': 'crypto'},
        'bep20': {'name': 'BEP20', 'type': 'crypto'},
        'bitcoin': {'name': 'Bitcoin', 'type': 'crypto'},
        'solana': {'name': 'Solana', 'type': 'crypto'},
        'binance': {'name': 'Binance Pay', 'type': 'payment'},
        'paypal': {'name': 'PayPal', 'type': 'payment'},
        'wise': {'name': 'Wise', 'type': 'bank'},
    }

    @classmethod
    @retry(stop=stop_after_attempt(3), wait=wait_fixed(2),
           retry=retry_if_exception_type(requests.RequestException))
    def verify_wallet(cls, network: str, account: str) -> Dict[str, Any]:
        """
        التحقق الكامل: الشكلي + الخارجي (اختياري) مع إعادة محاولة للاتصالات الفاشلة
        """
        net = network.lower().strip()
        account = account.strip()

        # 1. التحقق من دعم الشبكة
        if net not in cls.SUPPORTED_NETWORKS:
            return {
                'verified': False,
                'error': f'شبكة {network} غير مدعومة',
                'message': f'شبكة {network} غير مدعومة'
            }

        # 2. التحقق الشكلي
        format_result = cls._check_format(net, account)
        if not format_result.get('valid'):
            return {
                'verified': False,
                'error': format_result.get('error', 'صيغة غير صالحة'),
                'message': format_result.get('error', 'صيغة غير صالحة')
            }

        # 3. التحقق الخارجي (API) إن وجد
        external = cls._external_verification(net, account)
        if external:
            if external.get('verified'):
                return {
                    'verified': True,
                    'message': external.get('message', 'تم التحقق خارجياً'),
                    'details': external.get('details', {}),
                    'account_holder': external.get('account_holder'),
                    'risk_score': external.get('risk_score', 0)
                }
            else:
                return {
                    'verified': False,
                    'error': external.get('error', 'فشل التحقق الخارجي'),
                    'message': external.get('error', 'فشل التحقق الخارجي')
                }

        # 4. إذا لم يوجد تحقق خارجي، نقبل الشكلي مع تحذير
        return {
            'verified': True,
            'message': f'صيغة {net.upper()} صالحة (تحقق شكلي فقط)',
            'details': format_result.get('details', {}),
            'warning': 'لم يتم التحقق الخارجي، يوصى بالتحقق اليدوي'
        }

    @classmethod
    def _check_format(cls, network: str, account: str) -> Dict[str, Any]:
        """التحقق الشكلي حسب الشبكة"""
        net = network.lower()

        if net == 'iban':
            return cls._validate_iban(account)
        if net == 'swift':
            return cls._validate_swift(account)
        if net == 'payoneer':
            return cls._validate_payoneer(account)
        if net == 'local':
            return cls._validate_local(account)

        # التحقق من العملات المشفرة باستخدام مكتبات متخصصة
        return cls._validate_crypto(net, account)

    @classmethod
    def _validate_iban(cls, iban: str) -> Dict[str, Any]:
        """التحقق من صحة IBAN بشكل كامل"""
        iban = iban.upper().replace(' ', '').replace('-', '')

        # التحقق من الصيغة الأساسية
        if not re.match(r'^[A-Z]{2}[0-9]{2}[A-Z0-9]{4,30}$', iban):
            return {'valid': False, 'error': 'صيغة IBAN غير صحيحة'}

        # قائمة أطوال IBAN حسب الدولة
        iban_lengths = {
            'SA': 24, 'AE': 23, 'KW': 30, 'QA': 29, 'BH': 22,
            'OM': 23, 'JO': 30, 'EG': 29, 'LB': 28, 'TN': 24,
            'MA': 28, 'DZ': 26, 'IQ': 23, 'YE': 30, 'PS': 29,
            'GB': 22, 'FR': 27, 'DE': 22, 'IT': 27, 'ES': 24,
            'NL': 18, 'BE': 16, 'CH': 21, 'AT': 20, 'DK': 18,
            'FI': 18, 'NO': 15, 'SE': 24, 'PT': 25, 'IE': 22,
            'LU': 20, 'GR': 27, 'TR': 26, 'PL': 28, 'HU': 28,
            'CZ': 24, 'SK': 24, 'BG': 22, 'RO': 24, 'HR': 21
        }

        country = iban[:2]
        if country in iban_lengths and len(iban) != iban_lengths[country]:
            return {
                'valid': False,
                'error': f'طول IBAN غير صحيح لدولة {country} (يجب أن يكون {iban_lengths[country]})'
            }

        # التحقق من checksum (mod 97)
        try:
            rearranged = iban[4:] + iban[:4]
            numeric = ''
            for ch in rearranged:
                if ch.isdigit():
                    numeric += ch
                else:
                    numeric += str(ord(ch) - 55)
            if int(numeric) % 97 != 1:
                return {'valid': False, 'error': 'رقم التحقق غير صحيح (mod 97)'}
        except (ValueError, TypeError):
            return {'valid': False, 'error': 'قيمة غير صالحة للحساب'}

        return {
            'valid': True,
            'details': {
                'country': country,
                'country_name': cls._get_country_name(country),
                'bank_code': iban[4:8] if len(iban) > 7 else None
            }
        }

    @classmethod
    def _get_country_name(cls, code: str) -> str:
        """الحصول على اسم الدولة من الكود"""
        countries = {
            'SA': 'السعودية', 'AE': 'الإمارات', 'KW': 'الكويت',
            'QA': 'قطر', 'BH': 'البحرين', 'OM': 'عمان',
            'JO': 'الأردن', 'EG': 'مصر', 'LB': 'لبنان',
            'TN': 'تونس', 'MA': 'المغرب', 'DZ': 'الجزائر',
            'IQ': 'العراق', 'YE': 'اليمن', 'PS': 'فلسطين',
            'GB': 'بريطانيا', 'FR': 'فرنسا', 'DE': 'ألمانيا',
            'IT': 'إيطاليا', 'ES': 'إسبانيا', 'NL': 'هولندا',
            'BE': 'بلجيكا', 'CH': 'سويسرا', 'AT': 'النمسا',
            'DK': 'الدنمارك', 'FI': 'فنلندا', 'NO': 'النرويج',
            'SE': 'السويد', 'PT': 'البرتغال', 'IE': 'أيرلندا',
            'LU': 'لوكسمبورغ', 'GR': 'اليونان', 'TR': 'تركيا',
            'PL': 'بولندا', 'HU': 'هنغاريا', 'CZ': 'التشيك',
            'SK': 'سلوفاكيا', 'BG': 'بلغاريا', 'RO': 'رومانيا',
            'HR': 'كرواتيا'
        }
        return countries.get(code, code)

    @classmethod
    def _validate_swift(cls, swift: str) -> Dict[str, Any]:
        """التحقق من صحة رمز SWIFT"""
        swift = swift.upper().strip()

        if not re.match(r'^[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$', swift):
            return {'valid': False, 'error': 'صيغة SWIFT غير صحيحة'}

        # التحقق من أن الحرفين الثالث والرابع هما حروف (كود البنك)
        if not swift[:4].isalpha():
            return {'valid': False, 'error': 'كود البنك يجب أن يكون حروفاً'}

        return {
            'valid': True,
            'details': {
                'bank_code': swift[:4],
                'country': swift[4:6],
                'location': swift[6:8] if len(swift) >= 8 else None,
                'branch': swift[8:11] if len(swift) == 11 else 'HEAD OFFICE'
            }
        }

    @classmethod
    def _validate_payoneer(cls, account: str) -> Dict[str, Any]:
        """التحقق من صحة حساب Payoneer"""
        account = account.strip()

        # Payoneer ID (يبدأ بـ P متبوعاً بأرقام)
        if account.startswith('P') and account[1:].isdigit() and len(account) >= 8:
            return {
                'valid': True,
                'details': {'type': 'payoneer_id', 'id': account}
            }

        # Payoneer Email
        if re.match(r'^[^@]+@[^@]+\.[^@]+$', account):
            return {
                'valid': True,
                'details': {'type': 'email', 'email': account}
            }

        return {'valid': False, 'error': 'حساب Payoneer غير صالح (يجب أن يبدأ بـ P أو يكون بريداً إلكترونياً)'}

    @classmethod
    def _validate_local(cls, account: str) -> Dict[str, Any]:
        """التحقق من صحة الحساب المحلي"""
        account = account.strip()

        if not re.match(r'^[0-9]{8,30}$', account):
            return {'valid': False, 'error': 'رقم الحساب المحلي يجب أن يكون أرقاماً فقط (8-30 رقم)'}

        return {
            'valid': True,
            'details': {
                'type': 'local_account',
                'length': len(account),
                'masked': account[-4:].rjust(len(account), '*')
            }
        }

    @classmethod
    def _validate_crypto(cls, network: str, address: str) -> Dict[str, Any]:
        """التحقق من صحة عناوين العملات المشفرة"""
        address = address.strip()

        # استخدام مكتبات التحقق الفعلية
        try:
            if network in ['erc20', 'bep20']:
                from web3 import Web3
                return {
                    'valid': Web3.is_address(address),
                    'error': 'عنوان غير صالح' if not Web3.is_address(address) else None,
                    'details': {'checksum': Web3.to_checksum_address(address) if Web3.is_address(address) else None}
                }

            elif network == 'trc20':
                from tronpy import Tron
                client = Tron()
                valid = client.is_address(address)
                return {
                    'valid': valid,
                    'error': 'عنوان TRC20 غير صالح' if not valid else None,
                    'details': {'base58': address} if valid else {}
                }

            elif network == 'bitcoin':
                # التحقق من صيغة Bitcoin
                patterns = [
                    r'^[13][a-km-zA-HJ-NP-Z1-9]{25,34}$',  # P2PKH أو P2SH
                    r'^bc1[0-9a-zA-Z]{39,59}$'  # Bech32
                ]
                valid = any(re.match(p, address) for p in patterns)
                return {
                    'valid': valid,
                    'error': 'عنوان Bitcoin غير صالح' if not valid else None,
                    'details': {'type': 'legacy' if address.startswith(('1', '3')) else 'bech32'}
                }

            elif network == 'solana':
                # Solana addresses are base58 encoded 32-byte public keys
                import base58
                try:
                    decoded = base58.b58decode(address)
                    valid = len(decoded) == 32
                except:
                    valid = False
                return {
                    'valid': valid,
                    'error': 'عنوان Solana غير صالح' if not valid else None,
                    'details': {'length': len(address)} if valid else {}
                }

        except ImportError as e:
            logger.warning(f"مكتبة التحقق غير مثبتة لـ {network}: {e}")
            # العودة إلى التحقق الشكلي الأساسي
            return cls._validate_crypto_format_only(network, address)

        return {'valid': False, 'error': f'شبكة {network} غير مدعومة للتحقق'}

    @classmethod
    def _validate_crypto_format_only(cls, network: str, address: str) -> Dict[str, Any]:
        """التحقق الشكلي الأساسي للعملات المشفرة (بدون مكتبات)"""
        net = network.lower()
        patterns = {
            'erc20': r'^0x[a-fA-F0-9]{40}$',
            'bep20': r'^0x[a-fA-F0-9]{40}$',
            'trc20': r'^T[a-zA-Z0-9]{33}$',
            'bitcoin': r'^[13][a-km-zA-HJ-NP-Z1-9]{25,34}$|^bc1[0-9a-zA-Z]{39,59}$',
            'solana': r'^[1-9A-HJ-NP-Za-km-z]{43,44}$'
        }

        if net in patterns and re.match(patterns[net], address):
            return {'valid': True, 'details': {'format_only': True}}
        return {'valid': False, 'error': f'صيغة {net.upper()} غير صالحة'}

    @classmethod
    def _external_verification(cls, network: str, account: str) -> Optional[Dict[str, Any]]:
        """التحقق الخارجي عبر APIs مع إعادة محاولة"""
        net = network.lower()

        try:
            if net == 'trc20':
                return cls._verify_trc20(account)
            elif net == 'erc20':
                return cls._verify_evm(account, 'ethereum')
            elif net == 'bep20':
                return cls._verify_evm(account, 'bsc')
            elif net == 'iban':
                return cls._verify_iban(account)
            elif net == 'bitcoin':
                return cls._verify_bitcoin(account)
        except Exception as e:
            logger.warning(f"External verification failed for {net}: {e}")
            return None

    @classmethod
    @retry(stop=stop_after_attempt(2), wait=wait_fixed(1))
    def _verify_trc20(cls, address: str) -> Optional[Dict[str, Any]]:
        """التحقق من عنوان TRC20 عبر TronGrid API"""
        try:
            url = f"https://api.trongrid.io/v1/accounts/{address}"
            resp = requests.get(url, timeout=5)

            if resp.status_code == 200:
                data = resp.json()
                if data.get('data'):
                    account_data = data['data'][0]
                    return {
                        'verified': True,
                        'message': 'العنوان موجود على شبكة Tron',
                        'details': {
                            'source': 'trongrid',
                            'balance': account_data.get('balance', 0) / 1_000_000,
                            'bandwidth': account_data.get('bandwidth', {}).get('totalLimit', 0)
                        },
                        'risk_score': 0
                    }
            return {'verified': False, 'error': 'العنوان غير موجود أو لا يمكن التحقق'}
        except requests.RequestException as e:
            logger.warning(f"TRC20 verification request failed: {e}")
            return None

    @classmethod
    def _verify_evm(cls, address: str, chain: str) -> Optional[Dict[str, Any]]:
        """التحقق من عناوين EVM عبر Etherscan API"""
        # يمكن استخدام Etherscan API إذا وُجد مفتاح
        # حالياً نكتفي بالتحقق الشكلي
        return None

    @classmethod
    def _verify_iban(cls, iban: str) -> Optional[Dict[str, Any]]:
        """التحقق من IBAN عبر خدمة خارجية"""
        # يمكن استخدام APIs مثل https://openiban.com
        return None

    @classmethod
    def _verify_bitcoin(cls, address: str) -> Optional[Dict[str, Any]]:
        """التحقق من عنوان Bitcoin عبر blockchain.info"""
        try:
            url = f"https://blockchain.info/address/{address}?format=json"
            resp = requests.get(url, timeout=5)

            if resp.status_code == 200:
                data = resp.json()
                return {
                    'verified': True,
                    'message': 'العنوان موجود على شبكة Bitcoin',
                    'details': {
                        'source': 'blockchain.info',
                        'total_received': data.get('total_received', 0) / 1e8,
                        'total_sent': data.get('total_sent', 0) / 1e8
                    },
                    'risk_score': 0
                }
            return {'verified': False, 'error': 'العنوان غير موجود'}
        except requests.RequestException:
            return None

    @classmethod
    def calculate_risk_score(cls, wallet_data: Dict[str, Any]) -> int:
        """حساب درجة المخاطرة للمحفظة"""
        score = 0

        # 1. التحقق من حالة التحقق
        if not wallet_data.get('verified'):
            score += 30

        # 2. التحقق من عمر المحفظة
        if wallet_data.get('created_at'):
            from datetime import datetime, timedelta
            created = datetime.fromisoformat(wallet_data['created_at'])
            if created > datetime.utcnow() - timedelta(days=7):
                score += 20

        # 3. التحقق من وجود تحقق خارجي
        if wallet_data.get('verification_data', {}).get('source'):
            score -= 10

        # 4. التحقق من وجود Account Holder
        if wallet_data.get('account_holder'):
            score -= 15

        return max(0, min(100, score))
