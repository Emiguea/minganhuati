import hashlib
import json
from app import redis_client

CACHE_TTL = 3600


def _make_key(text):
    return f"pred:{hashlib.md5(text.encode('utf-8')).hexdigest()}"


def get_cached_prediction(text):
    try:
        key = _make_key(text)
        data = redis_client.get(key)
        if data:
            return json.loads(data)
    except Exception:
        pass
    return None


def set_cached_prediction(text, label, confidence):
    try:
        key = _make_key(text)
        data = json.dumps({'label': label, 'confidence': confidence})
        redis_client.setex(key, CACHE_TTL, data)
    except Exception:
        pass
