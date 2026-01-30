"""세션 관리 서비스

Redis 기반 세션 관리를 담당합니다.
"""
from typing import Optional, Dict, Any, List
import json
from datetime import datetime
from core.cache import cache_get_async, cache_set_async, cache_delete_async

# 세션 TTL (초)
SESSION_TTL = 3600
MAX_HISTORY = 20


async def get_session(session_id: str) -> Dict[str, Any]:
    """
    세션 가져오기
    
    Args:
        session_id: 세션 ID
    
    Returns:
        세션 데이터 (없으면 빈 딕셔너리)
    """
    if not session_id:
        return {}
    
    key = f"session:{session_id}"
    session = await cache_get_async(key)
    
    return session or {}


async def update_session(
    session_id: str,
    data: Optional[Dict[str, Any]] = None,
    **kwargs
) -> bool:
    """
    세션 업데이트
    
    Args:
        session_id: 세션 ID
        data: 업데이트할 데이터 (딕셔너리)
        **kwargs: 개별 필드
    
    Returns:
        성공 여부
    """
    if not session_id:
        return False
    
    # 기존 세션 로드
    session = await get_session(session_id)
    
    # 데이터 병합
    if data:
        session.update(data)
    
    if kwargs:
        session.update(kwargs)
    
    # 저장
    key = f"session:{session_id}"
    return await cache_set_async(key, session, ttl=SESSION_TTL)


async def clear_session(session_id: str) -> bool:
    """
    세션 삭제
    
    Args:
        session_id: 세션 ID
    
    Returns:
        성공 여부
    """
    if not session_id:
        return False
    
    key = f"session:{session_id}"
    return await cache_delete_async(key)


async def add_to_history(
    session_id: str,
    question: str,
    answer: str,
    query_type: Optional[str] = None
) -> bool:
    """
    대화 히스토리 추가
    
    Args:
        session_id: 세션 ID
        question: 사용자 질문
        answer: 시스템 응답
        query_type: 질의 유형
    
    Returns:
        성공 여부
    """
    if not session_id:
        return False
    
    # 기존 세션 로드
    session = await get_session(session_id)
    history = session.get("history", [])
    
    # 새 항목 추가
    entry = {
        "question": question,
        "answer": answer[:500] if answer else "",  # 길이 제한
        "query_type": query_type,
        "timestamp": datetime.now().isoformat()
    }
    
    history.append(entry)
    
    # 최대 개수 제한
    if len(history) > MAX_HISTORY:
        history = history[-MAX_HISTORY:]
    
    session["history"] = history
    
    # 저장
    key = f"session:{session_id}"
    return await cache_set_async(key, session, ttl=SESSION_TTL)


async def get_history(
    session_id: str,
    limit: int = MAX_HISTORY
) -> List[Dict[str, Any]]:
    """
    대화 히스토리 조회
    
    Args:
        session_id: 세션 ID
        limit: 최대 개수
    
    Returns:
        히스토리 리스트
    """
    session = await get_session(session_id)
    history = session.get("history", [])
    
    return history[-limit:] if limit else history


def build_history_context(
    history: List[Dict[str, Any]],
    max_turns: int = 3
) -> str:
    """
    히스토리를 컨텍스트 문자열로 변환
    
    Args:
        history: 히스토리 리스트
        max_turns: 최근 N턴
    
    Returns:
        컨텍스트 문자열
    """
    if not history:
        return ""
    
    recent = history[-max_turns:]
    
    parts = []
    for h in recent:
        q = h.get("question", "")
        a = h.get("answer", "")
        if q and a:
            parts.append(f"사용자: {q}")
            parts.append(f"시스템: {a[:200]}...")
    
    return "\n".join(parts)
