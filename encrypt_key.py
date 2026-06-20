# tools/encrypt_key.py
"""
أداة تشفير المفتاح الخاص للعملات المشفرة
استخدام:
    python tools/encrypt_key.py
سيطلب منك إدخال المفتاح الخاص ثم يعرض القيمة المشفرة.
"""

from cryptography.fernet import Fernet
import os
import sys

def get_encryption_key():
    """قراءة مفتاح التشفير من البيئة أو من الإدخال"""
    # حاول قراءة المفتاح من متغير البيئة
    key = os.environ.get('ENCRYPTION_KEY')
    if key:
        try:
            Fernet(key.encode())
            return key
        except Exception:
            pass
    
    # إذا لم يكن موجوداً أو غير صالح، اطلب من المستخدم إدخاله
    print("⚠️ لم يتم العثور على ENCRYPTION_KEY في البيئة.")
    print("الرجاء إدخال مفتاح التشفير (32 بايت Base64):")
    key = input("> ").strip()
    if not key:
        print("❌ لم يتم إدخال مفتاح. جارٍ الخروج.")
        sys.exit(1)
    
    try:
        Fernet(key.encode())
        return key
    except Exception as e:
        print(f"❌ مفتاح غير صالح: {e}")
        sys.exit(1)

def main():
    print("=" * 60)
    print("🔐 أداة تشفير المفتاح الخاص للعملات المشفرة")
    print("=" * 60)
    
    # الحصول على مفتاح التشفير
    encryption_key = get_encryption_key()
    fernet = Fernet(encryption_key.encode())
    
    # طلب المفتاح الخاص
    print("\n📌 أدخل المفتاح الخاص للعملات المشفرة (سيكون مخفياً):")
    private_key = input().strip()
    
    if not private_key:
        print("❌ لم يتم إدخال مفتاح خاص. جارٍ الخروج.")
        sys.exit(1)
    
    # تشفير المفتاح
    try:
        encrypted = fernet.encrypt(private_key.encode()).decode()
        print("\n" + "=" * 60)
        print("✅ المفتاح المشفر جاهز للاستخدام:")
        print("=" * 60)
        print(f"\n{encrypted}\n")
        print("=" * 60)
        print("📋 انسخ القيمة أعلاه وضعها في ملف .env كالتالي:")
        print(f"CRYPTO_PRIVATE_KEY={encrypted}")
        print("=" * 60)
    except Exception as e:
        print(f"❌ فشل التشفير: {e}")
        sys.exit(1)

if __name__ == '__main__':
    main()
