from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from Transaction.config import Config

limiter = Limiter(key_func=get_remote_address, storage_uri=Config.RATELIMIT_STORAGE_URL or "memory://")

def transfer_limit(f):
    return limiter.limit("5 per minute")(f)  # مثال، يمكن تعديله
