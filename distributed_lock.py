# services/distributed_lock.py
import redis
from flask import current_app
import time

class DistributedLock:
    def __init__(self, key, timeout=10):
        self.key = f"lock:{key}"
        self.timeout = timeout
        self.redis = redis.from_url(current_app.config['REDIS_URL'])

    def acquire(self):
        return self.redis.setnx(self.key, 'locked') and self.redis.expire(self.key, self.timeout)

    def release(self):
        self.redis.delete(self.key)

    def __enter__(self):
        if not self.acquire():
            raise RuntimeError("Could not acquire lock")
        return self

    def __exit__(self, *args):
        self.release()
