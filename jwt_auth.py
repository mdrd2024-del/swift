"""
مصادقة JWT للـ API عديم الحالة
"""

import jwt
import logging
from datetime import datetime, timedelta
from functools import wraps
from flask import request, jsonify, current_app
from flask_login import current_user
from Transaction.database import db, User

logger = logging.getLogger(__name__)

class JWTAuth:
    """خدمة مصادقة JWT"""

    @staticmethod
    def generate_token(user_id: int, expires_in: int = 3600) -> str:
        """إنشاء توكن JWT"""
        try:
            payload = {
                'user_id': user_id,
                'exp': datetime.utcnow() + timedelta(seconds=expires_in),
                'iat': datetime.utcnow(),
                'iss': current_app.config.get('JWT_ISSUER', 'money-transfer-system')
            }
            secret = current_app.config.get('JWT_SECRET_KEY')
            return jwt.encode(payload, secret, algorithm='HS256')
        except Exception as e:
            logger.error(f"JWT generation error: {e}")
            return None

    @staticmethod
    def decode_token(token: str) -> dict:
        """فك تشفير توكن JWT"""
        try:
            secret = current_app.config.get('JWT_SECRET_KEY')
            return jwt.decode(token, secret, algorithms=['HS256'])
        except jwt.ExpiredSignatureError:
            return {'error': 'Token expired'}
        except jwt.InvalidTokenError:
            return {'error': 'Invalid token'}

    @staticmethod
    def get_user_from_token(token: str):
        """الحصول على المستخدم من التوكن"""
        payload = JWTAuth.decode_token(token)
        if payload.get('error'):
            return None
        user_id = payload.get('user_id')
        if user_id:
            return User.query.get(user_id)
        return None

def jwt_required(f):
    """Decorator للتحقق من JWT"""
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get('Authorization')
        if not auth_header or not auth_header.startswith('Bearer '):
            return jsonify({'error': 'Missing or invalid authorization header'}), 401

        token = auth_header.split(' ')[1]
        payload = JWTAuth.decode_token(token)
        
        if payload.get('error'):
            return jsonify({'error': payload['error']}), 401

        user = User.query.get(payload.get('user_id'))
        if not user or not user.is_active:
            return jsonify({'error': 'User not found or inactive'}), 401

        # إضافة المستخدم إلى الطلب
        request.jwt_user = user
        return f(*args, **kwargs)
    return decorated

def jwt_permission_required(permission: str):
    """Decorator للتحقق من صلاحية معينة"""
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            user = getattr(request, 'jwt_user', None)
            if not user:
                return jsonify({'error': 'User not authenticated'}), 401

            if not hasattr(user, permission) or not getattr(user, permission):
                return jsonify({'error': f'Permission {permission} required'}), 403

            return f(*args, **kwargs)
        return decorated
    return decorator

def jwt_refresh_required(f):
    """Decorator لتحديث التوكن"""
    @wraps(f)
    def decorated(*args, **kwargs):
        # توليد توكن جديد
        user = getattr(request, 'jwt_user', None)
        if not user:
            return jsonify({'error': 'User not authenticated'}), 401

        new_token = JWTAuth.generate_token(user.id)
        return jsonify({
            'success': True,
            'token': new_token,
            'expires_in': 3600
        })
    return decorated
