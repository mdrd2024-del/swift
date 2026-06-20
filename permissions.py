"""
التحقق من الصلاحيات - نسخة محسنة وآمنة
"""

from functools import wraps
from flask import flash, redirect, url_for
from flask_login import current_user

def permission_required(permission):
    """
    Decorator للتحقق من صلاحية معينة
    
    Args:
        permission: اسم الصلاحية المطلوبة (مثل 'can_transfer')
    
    Returns:
        decorated_function: الدالة المزخرفة
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # ✅ التحقق من تسجيل الدخول
            if not current_user.is_authenticated:
                flash('يرجى تسجيل الدخول أولاً', 'warning')
                return redirect(url_for('auth.login'))
            
            # ✅ التحقق من الصلاحية
            if not hasattr(current_user, permission):
                flash(f'⚠️ صلاحية {permission} غير معروفة', 'danger')
                return redirect(url_for('main.dashboard'))
            
            # ✅ التحقق من الصلاحية أو أن المستخدم مشرف
            if not getattr(current_user, permission, False) and not current_user.is_admin:
                flash('⚠️ غير مصرح لك بالوصول إلى هذه الصفحة', 'danger')
                return redirect(url_for('main.dashboard'))  # ✅ تم التغيير من main.index إلى main.dashboard
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator
