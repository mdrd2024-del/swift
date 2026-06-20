import pyotp
import qrcode
from io import BytesIO
import base64

def generate_totp_secret():
    """توليد سر TOTP جديد"""
    return pyotp.random_base32()

def get_totp_uri(secret, email):
    """إنشاء URI لتطبيق Google Authenticator"""
    return pyotp.totp.TOTP(secret).provisioning_uri(name=email, issuer_name="PaymentPlatform")

def verify_totp(secret, token):
    """التحقق من صحة الرمز"""
    totp = pyotp.TOTP(secret)
    return totp.verify(token)

def generate_qr_code(uri):
    """إنشاء صورة QR كـ base64 لعرضها في الواجهة"""
    qr = qrcode.QRCode(box_size=10, border=4)
    qr.add_data(uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    return base64.b64encode(buffered.getvalue()).decode()
