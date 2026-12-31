import logging
import redis
import json
import os


logger = logging.getLogger(__name__)


class RedisCache:
    def __init__(self, host: str, port: int):
        options = dict(decode_responses=True, socket_connect_timeout=2, socket_timeout=3)
        url = os.getenv("REDIS_URL")
        self.r = (redis.Redis.from_url(url, **options) if url else
                  redis.Redis(host=host, port=port, db=0, **options))

    def set(self, key: str, value, expiration_seconds: int = 300):
        try:
            json_value = json.dumps(value)
            self.r.setex(key, expiration_seconds, json_value)
        except redis.exceptions.RedisError:
            logger.warning("Redis cache operation unavailable")

    def get(self, key: str):
        try:
            json_value = self.r.get(key)
            if json_value:
                return json.loads(json_value)
            return None
        except (redis.exceptions.RedisError, json.JSONDecodeError):
            logger.warning("Redis cache operation unavailable")
            return None

    def delete(self, key: str) -> bool:
        """
        Delete a key from Redis cache

        Args:
            key: The cache key to delete

        Returns:
            True if key was deleted, False otherwise
        """
        try:
            return self.r.delete(key) > 0
        except redis.exceptions.RedisError:
            logger.warning("Redis cache operation unavailable")
            return False

    def delete_pattern(self, pattern: str) -> int:
        """
        Delete keys from Redis cache matching a pattern

        Args:
            pattern: The pattern to match keys against

        Returns:
            Number of keys deleted
        """
        try:
            count = 0
            for key in self.r.scan_iter(match=pattern):
                self.r.delete(key)
                count += 1
            return count
        except redis.exceptions.RedisError:
            logger.warning("Redis cache operation unavailable")
            return 0


host = os.getenv("REDIS_HOST", "redis")
port = os.getenv("REDIS_PORT", 6379)
redis_cache = RedisCache(host, port)
