from Transaction.database import db, AuditLog
from flask import request

def log_audit(user_id, action, details=None, ip_address=None):
    if ip_address is None:
        ip_address = request.remote_addr
    audit = AuditLog(
        user_id=user_id,
        action=action,
        ip_address=ip_address,
        details=details or {}
    )
    db.session.add(audit)
    db.session.commit()
