import enum
import json
import uuid
import hashlib
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from sqlalchemy import Index
from werkzeug.security import generate_password_hash, check_password_hash
from Transaction.config import Config

db = SQLAlchemy()

# تعريف قيم الحالات كـ Enum للاستخدام داخل الكود فقط
class TransactionStatus(enum.Enum):
    PENDING = 'pending'
    PAID = 'paid'
    PROCESSING = 'processing'
    COMPLETED = 'completed'
    FAILED = 'failed'
    REFUNDED = 'refunded'

class WalletVerificationStatus(enum.Enum):
    PENDING = 'pending'
    VERIFIED = 'verified'
    FAILED = 'failed'

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    public_id = db.Column(db.String(36), unique=True, default=lambda: str(uuid.uuid4()))
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(200), nullable=False)
    full_name = db.Column(db.String(200))
    phone = db.Column(db.String(20))
    center_type = db.Column(db.String(50))
    is_admin = db.Column(db.Boolean, default=False)
    can_add_user = db.Column(db.Boolean, default=False)
    can_transfer = db.Column(db.Boolean, default=True)
    can_wallet_address = db.Column(db.Boolean, default=False)
    can_view_users = db.Column(db.Boolean, default=False)
    can_financial_trans = db.Column(db.Boolean, default=False)
    can_active_wallet = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True)
    two_factor_secret = db.Column(db.String(100))
    two_factor_enabled = db.Column(db.Boolean, default=False)
    backup_codes = db.Column(db.JSON, default=list)
    failed_login_attempts = db.Column(db.Integer, default=0)
    locked_until = db.Column(db.DateTime)
    last_login = db.Column(db.DateTime)
    last_ip = db.Column(db.String(45))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)

    wallets = db.relationship('Wallet', backref='owner', lazy='dynamic')
    transactions = db.relationship('Transaction', backref='user', lazy='dynamic')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def role(self):
        return 'admin' if self.is_admin else 'user'

    def has_permission(self, permission: str) -> bool:
        """التحقق من صلاحية معينة، مع إعطاء صلاحية كاملة للمدير"""
        if self.is_admin:
            return True
        return getattr(self, permission, False)

class Wallet(db.Model):
    __tablename__ = 'wallets'
    __table_args__ = (
        Index('idx_wallet_account_hash', 'account_number_hash'),
        Index('idx_wallet_created_by', 'created_by'),
    )
    id = db.Column(db.Integer, primary_key=True)
    wallet_name = db.Column(db.String(100), nullable=False)
    _account_number_encrypted = db.Column('account_number_encrypted', db.Text, nullable=False)
    account_number_hash = db.Column(db.String(64), nullable=False, unique=True)
    network = db.Column(db.String(50), nullable=False)
    currency = db.Column(db.String(3), default='USD')
    is_active = db.Column(db.Boolean, default=True)
    _bank_details = db.Column('bank_details_encrypted', db.Text, nullable=True)
    _account_holder = db.Column('account_holder_encrypted', db.String(255), nullable=True)
    verification_status = db.Column(db.Enum(WalletVerificationStatus), default=WalletVerificationStatus.PENDING)
    verification_data = db.Column(db.JSON, default=dict)
    verified_at = db.Column(db.DateTime)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def account_number(self):
        if not self._account_number_encrypted:
            return None
        return Config.decrypt_value(self._account_number_encrypted)

    @account_number.setter
    def account_number(self, value):
        if value:
            self._account_number_encrypted = Config.encrypt_value(str(value))
            self.account_number_hash = hashlib.sha256(str(value).encode()).hexdigest()
        else:
            self._account_number_encrypted = None
            self.account_number_hash = None

    @property
    def bank_details(self):
        if not self._bank_details:
            return {}
        return json.loads(Config.decrypt_value(self._bank_details))

    @bank_details.setter
    def bank_details(self, value):
        self._bank_details = Config.encrypt_value(json.dumps(value)) if value else None

    @property
    def account_holder(self):
        return Config.decrypt_value(self._account_holder) if self._account_holder else None

    @account_holder.setter
    def account_holder(self, value):
        self._account_holder = Config.encrypt_value(value) if value else None

class Transaction(db.Model):
    __tablename__ = 'transactions'
    __table_args__ = (
        Index('idx_tx_user_status', 'user_id', 'status'),
        Index('idx_tx_payment_intent', 'payment_intent_id'),
        Index('idx_tx_idempotency', 'idempotency_key'),
    )
    id = db.Column(db.Integer, primary_key=True)
    transaction_id = db.Column(db.String(50), unique=True, nullable=False,
                              default=lambda: f"TXN_{uuid.uuid4().hex[:12].upper()}")
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    idempotency_key = db.Column(db.String(255), unique=True, nullable=True)
    amount = db.Column(db.Float, nullable=False)
    fee = db.Column(db.Float, default=0.0)
    net_amount = db.Column(db.Float, nullable=False)
    currency = db.Column(db.String(3), default='USD')
    recipient_account_hash = db.Column(db.String(64), nullable=False)
    recipient_name = db.Column(db.String(200))
    recipient_email = db.Column(db.String(120))
    recipient_phone = db.Column(db.String(20))
    _card_data = db.Column('card_data_encrypted', db.Text, nullable=True)

    # تغيير النوع إلى String لتجنب مشاكل Enum في PostgreSQL
    status = db.Column(db.String(50), nullable=False, default=TransactionStatus.PENDING.value)

    error_message = db.Column(db.String(500))
    payment_intent_id = db.Column(db.String(200))
    payout_id = db.Column(db.String(200))
    payout_network = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = db.Column(db.DateTime)

    def set_card_data(self, last4, holder_name, brand, expiry):
        data = {'last4': last4, 'holder_name': holder_name, 'brand': brand, 'expiry': expiry}
        self._card_data = Config.encrypt_value(json.dumps(data))

    def get_card_data(self):
        if not self._card_data:
            return {}
        return json.loads(Config.decrypt_value(self._card_data))

    def mark_paid(self, payment_intent_id):
        self.status = TransactionStatus.PAID.value
        self.payment_intent_id = payment_intent_id
        self.updated_at = datetime.utcnow()

    def start_processing(self):
        self.status = TransactionStatus.PROCESSING.value
        self.updated_at = datetime.utcnow()

    def complete(self, payout_id, network):
        self.status = TransactionStatus.COMPLETED.value
        self.payout_id = payout_id
        self.payout_network = network
        self.completed_at = datetime.utcnow()
        self.updated_at = datetime.utcnow()

    def fail(self, error):
        self.status = TransactionStatus.FAILED.value
        self.error_message = error
        self.updated_at = datetime.utcnow()

    def refund(self):
        self.status = TransactionStatus.REFUNDED.value
        self.updated_at = datetime.utcnow()

class LedgerEntry(db.Model):
    __tablename__ = 'ledger_entries'
    id = db.Column(db.Integer, primary_key=True)
    transaction_id = db.Column(db.Integer, db.ForeignKey('transactions.id'), nullable=False)
    account_type = db.Column(db.String(50))
    account_id = db.Column(db.Integer)
    amount = db.Column(db.Float, nullable=False)
    currency = db.Column(db.String(3), default='USD')
    entry_type = db.Column(db.String(10))  # DR / CR
    reference = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    transaction = db.relationship('Transaction', backref=db.backref('ledger_entries', lazy='dynamic'))

class PayoutLog(db.Model):
    __tablename__ = 'payout_logs'
    id = db.Column(db.Integer, primary_key=True)
    transaction_id = db.Column(db.Integer, db.ForeignKey('transactions.id'), nullable=False)
    network = db.Column(db.String(50), nullable=False)
    recipient_account = db.Column(db.String(200), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    currency = db.Column(db.String(3), default='USD')
    status = db.Column(db.String(20), default='pending')
    external_reference = db.Column(db.String(200))
    response_data = db.Column(db.Text)
    retry_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    transaction = db.relationship('Transaction', backref=db.backref('payout_logs', lazy='dynamic'))

class AuditLog(db.Model):
    __tablename__ = 'audit_logs'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    action = db.Column(db.String(100), nullable=False)
    ip_address = db.Column(db.String(45))
    details = db.Column(db.JSON)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref=db.backref('audit_logs', lazy='dynamic'))

class WebhookLog(db.Model):
    __tablename__ = 'webhook_logs'
    id = db.Column(db.Integer, primary_key=True)
    provider = db.Column(db.String(50))
    event_type = db.Column(db.String(100))
    payload = db.Column(db.JSON)
    processed = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Balance(db.Model):
    __tablename__ = 'balances'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    currency = db.Column(db.String(10), default='USD')
    amount = db.Column(db.Float, default=0.0)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = db.relationship('User', backref=db.backref('balances', lazy='dynamic'))

class KYC(db.Model):
    __tablename__ = 'kyc'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    status = db.Column(db.String(20), default='pending')
    document_type = db.Column(db.String(50))
    document_id = db.Column(db.String(255))
    verified_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref=db.backref('kyc', uselist=False))
