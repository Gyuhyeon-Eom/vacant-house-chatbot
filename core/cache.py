"""Redis 캐시 클라이언트

비동기 Redis 캐시 연산을 담당합니다.
"""
from typing import Optional, Any
import json
import asyncio

# Redis 클라이언트 (런타임에 초기화)
_redis_client = None


async def init_redis():
    """Redis 클라이언트 초기화"""
    global _redis_client
    
    if _redis_client is not None:
        return _redis_client
    
    try:
        import redis.asyncio as redis
        from config.settings import get_settings
        
        settings = get_settings()
        redis_config = settings.redis
        
        _redis_client = redis.Redis(
            host=redis_config.host,
            port=redis_config.port,
            password=redis_config.password,
            db=redis_config.db,
            decode_responses=True,
            socket_connect_timeout=redis_config.connect_timeout,
            socket_timeout=redis_config.socket_timeout,
        )
        
        # 연결 테스트
        await _redis_client.ping()
        print("[CACHE] Redis client initialized")
        
        return _redis_client
        
    except Exception as e:
        print(f"[WARN] Redis init failed: {e}")
        return None


async def get_redis():
    """Redis 클라이언트 가져오기"""
    global _redis_client
    if _redis_client is None:
        await init_redis()
    return _redis_client


async def cache_get_async(key: str) -> Optional[Any]:
    """
    캐시 조회 (비동기)
    
    Args:
        key: 캐시 키
    
    Returns:
        캐시된 값 또는 None
    """
    try:
        client = await get_redis()
        if client is None:
            return None
        
        value = await client.get(key)
        if value:
            return json.loads(value)
        return None
        
    except Exception as e:
        print(f"[CACHE] Get failed for {key}: {e}")
        return None


async def cache_set_async(
    key: str,
    value: Any,
    ttl: int = 3600
) -> bool:
    """
    캐시 저장 (비동기)
    
    Args:
        key: 캐시 키
        value: 저장할 값
        ttl: 만료 시간 (초)
    
    Returns:
        성공 여부
    """
    try:
        client = await get_redis()
        if client is None:
            return False
        
        serialized = json.dumps(value, ensure_ascii=False, default=str)
        await client.setex(key, ttl, serialized)
        return True
        
    except Exception as e:
        print(f"[CACHE] Set failed for {key}: {e}")
        return False


async def cache_delete_async(key: str) -> bool:
    """캐시 삭제"""
    try:
        client = await get_redis()
        if client is None:
            return False
        
        await client.delete(key)
        return True
        
    except Exception as e:
        print(f"[CACHE] Delete failed for {key}: {e}")
        return False


def check_connection() -> bool:
    """Redis 연결 상태 확인"""
    try:
        import redis
        from config.settings import get_settings
        
        settings = get_settings()
        redis_config = settings.redis
        
        client = redis.Redis(
            host=redis_config.host,
            port=redis_config.port,
            password=redis_config.password,
            db=redis_config.db,
            socket_connect_timeout=2,
        )
        
        return client.ping()
        
    except Exception:
        return False


async def close_redis():
    """Redis 클라이언트 종료"""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.close()
        _redis_client = None
        print("[CACHE] Redis client closed")
