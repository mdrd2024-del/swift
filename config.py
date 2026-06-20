import os
from dotenv import load_dotenv
from cryptography.fernet import Fernet

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
dotenv_path = os.path.join(BASE_DIR, '.env')
if os.path.exists(dotenv_path):
    load_dotenv(dotenv_path)

class Config:
    # ---------- Flask Core ----------
    SECRET_KEY = os.environ.get('SECRET_KEY', os.urandom(24).hex())
    DEBUG = os.environ.get('DEBUG', 'False').lower() == 'true'
    BASE_URL = os.environ.get('BASE_URL', 'http://localhost:5000')
    ENVIRONMENT = os.environ.get('ENVIRONMENT', 'development')

    # ---------- Database ----------
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL', 'sqlite:///database.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_size': 10,
        'pool_recycle': 3600,
        'pool_pre_ping': True
    }

    # ---------- Session (✅ Filesystem بدلاً من Redis) ----------
    SESSION_TYPE = 'filesystem'
    SESSION_PERMANENT = False
    SESSION_USE_SIGNER = True
    SESSION_KEY_PREFIX = 'session:'
    
    # إنشاء مجلد الجلسات
    SESSION_FILE_DIR = os.path.join(BASE_DIR, 'flask_session')
    if not os.path.exists(SESSION_FILE_DIR):
        os.makedirs(SESSION_FILE_DIR)

    # ---------- CSRF ----------
    WTF_CSRF_ENABLED = True
    WTF_CSRF_SECRET_KEY = os.environ.get('WTF_CSRF_SECRET_KEY', SECRET_KEY)

    # ---------- Encryption ----------
    ENCRYPTION_KEY = os.environ.get('ENCRYPTION_KEY')
    if not ENCRYPTION_KEY:
        ENCRYPTION_KEY = Fernet.generate_key().decode()
        print("⚠️ WARNING: ENCRYPTION_KEY not set, generated temporary key.")
    FERNET = Fernet(ENCRYPTION_KEY.encode())

    @staticmethod
    def encrypt_value(value: str) -> str:
        if not value:
            return ""
        return Config.FERNET.encrypt(value.encode()).decode()

    @staticmethod
    def decrypt_value(encrypted_value: str) -> str:
        if not encrypted_value:
            return ""
        return Config.FERNET.decrypt(encrypted_value.encode()).decode()

    # ---------- Transfer Limits (✅ إلغاء الرسوم) ----------
    MIN_TRANSFER_AMOUNT = float(os.environ.get('MIN_TRANSFER_AMOUNT', '1.0'))
    MAX_TRANSFER_AMOUNT = float(os.environ.get('MAX_TRANSFER_AMOUNT', '10000.0'))
    DAILY_TRANSFER_LIMIT = float(os.environ.get('DAILY_TRANSFER_LIMIT', '50000.0'))
    TRANSFER_FEE_PERCENT = 0.0  # ✅ إلغاء الرسوم

    # ---------- Stripe ----------
    STRIPE_SECRET_KEY = os.environ.get('STRIPE_SECRET_KEY')
    STRIPE_PUBLISHABLE_KEY = os.environ.get('STRIPE_PUBLISHABLE_KEY')
    STRIPE_WEBHOOK_SECRET = os.environ.get('STRIPE_WEBHOOK_SECRET')

    # ---------- PayPal ----------
    PAYPAL_CLIENT_ID = os.environ.get('PAYPAL_CLIENT_ID')
    PAYPAL_CLIENT_SECRET = os.environ.get('PAYPAL_CLIENT_SECRET')
    PAYPAL_MODE = os.environ.get('PAYPAL_MODE', 'sandbox')

    @property
    def PAYPAL_API_URL(self):
        return 'https://api-m.paypal.com' if self.PAYPAL_MODE == 'live' else 'https://api-m.sandbox.paypal.com'

    # ---------- Binance ----------
    BINANCE_API_KEY = os.environ.get('BINANCE_API_KEY')
    BINANCE_SECRET_KEY = os.environ.get('BINANCE_SECRET_KEY')
    BINANCE_BASE_URL = os.environ.get('BINANCE_BASE_URL', 'https://api.binance.com')

    # ---------- Wise ----------
    WISE_API_TOKEN = os.environ.get('WISE_API_TOKEN')
    WISE_PROFILE_ID = os.environ.get('WISE_PROFILE_ID')
    WISE_BASE_URL = os.environ.get('WISE_BASE_URL', 'https://api.transferwise.com')

    # ---------- Payoneer ----------
    PAYONEER_PARTNER_ID = os.environ.get('PAYONEER_PARTNER_ID')
    PAYONEER_API_USER = os.environ.get('PAYONEER_API_USER')
    PAYONEER_API_PASSWORD = os.environ.get('PAYONEER_API_PASSWORD')
    PAYONEER_BASE_URL = os.environ.get('PAYONEER_BASE_URL', 'https://api.sandbox.payoneer.com')

    # ---------- Crypto ----------
    _CRYPTO_PRIVATE_KEY_ENCRYPTED = os.environ.get('CRYPTO_PRIVATE_KEY', '')

    @property
    def CRYPTO_PRIVATE_KEY(self):
        if not self._CRYPTO_PRIVATE_KEY_ENCRYPTED:
            return None
        try:
            return Config.decrypt_value(self._CRYPTO_PRIVATE_KEY_ENCRYPTED)
        except Exception:
            return self._CRYPTO_PRIVATE_KEY_ENCRYPTED

    CRYPTO_PUBLIC_KEY = os.environ.get('CRYPTO_PUBLIC_KEY')
    INFURA_PROJECT_ID = os.environ.get('INFURA_PROJECT_ID')
    SOLANA_RPC_URL = os.environ.get('SOLANA_RPC_URL', 'https://api.mainnet-beta.solana.com')
    BITCOIN_NETWORK = os.environ.get('BITCOIN_NETWORK', 'testnet')
    TRONGRID_API_KEY = os.environ.get('TRONGRID_API_KEY')

    # ---------- Celery (✅ Memory للتطوير) ----------
    CELERY_BROKER_URL = os.environ.get('CELERY_BROKER_URL', 'memory://')
    CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND', 'memory://')

    # ---------- Rate Limiting (✅ Memory للتطوير) ----------
    RATELIMIT_STORAGE_URL = os.environ.get('RATELIMIT_STORAGE_URL', 'memory://')
    RATELIMIT_DEFAULT = os.environ.get('RATELIMIT_DEFAULT', '200 per day;50 per hour')

    # ---------- Sentry ----------
    SENTRY_DSN = os.environ.get('SENTRY_DSN')

    # ---------- Logging ----------
    LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO')
    LOG_FILE = 'logs/app.log'

    # ---------- Authorize.Net ----------
    AUTHORIZE_API_LOGIN_ID = os.environ.get('AUTHORIZE_API_LOGIN_ID')
    AUTHORIZE_TRANSACTION_KEY = os.environ.get('AUTHORIZE_TRANSACTION_KEY')
    AUTHORIZE_PUBLIC_CLIENT_KEY = os.environ.get('AUTHORIZE_PUBLIC_CLIENT_KEY')
    AUTHORIZE_WEBHOOK_KEY = os.environ.get('AUTHORIZE_WEBHOOK_KEY')
    AUTHORIZE_SANDBOX = os.environ.get('AUTHORIZE_SANDBOX', 'True').lower() == 'true'

    # ---------- Braintree ----------
    BRAINTREE_MERCHANT_ID = os.environ.get('BRAINTREE_MERCHANT_ID')
    BRAINTREE_PUBLIC_KEY = os.environ.get('BRAINTREE_PUBLIC_KEY')
    BRAINTREE_PRIVATE_KEY = os.environ.get('BRAINTREE_PRIVATE_KEY')
    BRAINTREE_WEBHOOK_KEY = os.environ.get('BRAINTREE_WEBHOOK_KEY')
    BRAINTREE_SANDBOX = os.environ.get('BRAINTREE_SANDBOX', 'True').lower() == 'true'

    # ---------- Adyen ----------
    ADYEN_API_KEY = os.environ.get('ADYEN_API_KEY')
    ADYEN_MERCHANT_ACCOUNT = os.environ.get('ADYEN_MERCHANT_ACCOUNT')
    ADYEN_HMAC_KEY = os.environ.get('ADYEN_HMAC_KEY')
    ADYEN_3DS_ENABLED = os.environ.get('ADYEN_3DS_ENABLED', 'True').lower() == 'true'
    ADYEN_SANDBOX = os.environ.get('ADYEN_SANDBOX', 'True').lower() == 'true'

    # ---------- Checkout.com ----------
    CHECKOUT_SECRET_KEY = os.environ.get('CHECKOUT_SECRET_KEY')
    CHECKOUT_PUBLIC_KEY = os.environ.get('CHECKOUT_PUBLIC_KEY')
    CHECKOUT_WEBHOOK_KEY = os.environ.get('CHECKOUT_WEBHOOK_KEY')
    CHECKOUT_SANDBOX = os.environ.get('CHECKOUT_SANDBOX', 'True').lower() == 'true'

    # ---------- Cybersource ----------
    CYBERSOURCE_MERCHANT_ID = os.environ.get('CYBERSOURCE_MERCHANT_ID')
    CYBERSOURCE_API_KEY = os.environ.get('CYBERSOURCE_API_KEY')
    CYBERSOURCE_SECRET_KEY = os.environ.get('CYBERSOURCE_SECRET_KEY')
    CYBERSOURCE_WEBHOOK_KEY = os.environ.get('CYBERSOURCE_WEBHOOK_KEY')
    CYBERSOURCE_3DS_ENABLED = os.environ.get('CYBERSOURCE_3DS_ENABLED', 'True').lower() == 'true'
    CYBERSOURCE_SANDBOX = os.environ.get('CYBERSOURCE_SANDBOX', 'True').lower() == 'true'

    # ---------- JWT ----------
    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_KEY')
    if not JWT_SECRET_KEY:
        JWT_SECRET_KEY = os.environ.get('SECRET_KEY', os.urandom(32).hex())
    JWT_REFRESH_SECRET_KEY = os.environ.get('JWT_REFRESH_SECRET_KEY', JWT_SECRET_KEY)
    JWT_ISSUER = os.environ.get('JWT_ISSUER', 'money-transfer-system')
    JWT_AUDIENCE = os.environ.get('JWT_AUDIENCE', 'api')
    JWT_ACCESS_TOKEN_EXPIRES = int(os.environ.get('JWT_ACCESS_TOKEN_EXPIRES', 3600))
    JWT_REFRESH_TOKEN_EXPIRES = int(os.environ.get('JWT_REFRESH_TOKEN_EXPIRES', 86400))
