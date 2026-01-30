"""채팅 로그 및 피드백 관리 서비스

채팅 로그 저장, 피드백 관리, 통계를 담당합니다.
"""
from typing import Optional, Dict, Any, List
import uuid
from datetime import datetime, timedelta
from core.cache import cache_get_async, cache_set_async

# 로그 TTL (90일)
LOG_TTL = 90 * 24 * 3600


async def save_chat_log(
    session_id: str,
    question: str,
    answer: str,
    query_types: List[str],
    sql: Optional[str] = None,
    sources: Optional[List[Dict[str, Any]]] = None
) -> str:
    """
    채팅 로그 저장
    
    Args:
        session_id: 세션 ID
        question: 사용자 질문
        answer: 시스템 응답
        query_types: 질의 유형 리스트
        sql: 실행된 SQL
        sources: 참고 문서
    
    Returns:
        로그 ID
    """
    log_id = str(uuid.uuid4())
    
    log_data = {
        "id": log_id,
        "session_id": session_id,
        "question": question,
        "answer": answer,
        "query_types": query_types,
        "sql": sql,
        "sources": sources,
        "feedback": None,
        "comment": None,
        "created_at": datetime.now().isoformat()
    }
    
    # 로그 저장
    key = f"chat_log:{log_id}"
    await cache_set_async(key, log_data, ttl=LOG_TTL)
    
    # 세션별 로그 목록에 추가
    session_logs_key = f"session_logs:{session_id}"
    session_logs = await cache_get_async(session_logs_key) or []
    session_logs.append(log_id)
    
    # 최근 100개만 유지
    if len(session_logs) > 100:
        session_logs = session_logs[-100:]
    
    await cache_set_async(session_logs_key, session_logs, ttl=LOG_TTL)
    
    return log_id


async def save_feedback(
    log_id: str,
    feedback: str,
    comment: Optional[str] = None
) -> bool:
    """
    피드백 저장
    
    Args:
        log_id: 로그 ID
        feedback: 피드백 (like/dislike)
        comment: 코멘트
    
    Returns:
        성공 여부
    """
    key = f"chat_log:{log_id}"
    log_data = await cache_get_async(key)
    
    if not log_data:
        return False
    
    log_data["feedback"] = feedback
    log_data["comment"] = comment
    log_data["feedback_at"] = datetime.now().isoformat()
    
    return await cache_set_async(key, log_data, ttl=LOG_TTL)


async def get_chat_log_by_id(log_id: str) -> Optional[Dict[str, Any]]:
    """로그 ID로 조회"""
    key = f"chat_log:{log_id}"
    return await cache_get_async(key)


async def get_chat_logs(
    session_id: Optional[str] = None,
    feedback_filter: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    page: int = 1,
    size: int = 20
) -> Dict[str, Any]:
    """
    채팅 로그 조회
    
    Args:
        session_id: 세션 ID 필터
        feedback_filter: 피드백 필터
        start_date: 시작일
        end_date: 종료일
        page: 페이지 번호
        size: 페이지 크기
    
    Returns:
        로그 목록 및 메타 정보
    """
    logs = []
    
    if session_id:
        # 세션별 로그 조회
        session_logs_key = f"session_logs:{session_id}"
        log_ids = await cache_get_async(session_logs_key) or []
        
        for log_id in log_ids:
            log_data = await get_chat_log_by_id(log_id)
            if log_data:
                logs.append(log_data)
    
    # 필터링
    if feedback_filter:
        logs = [l for l in logs if l.get("feedback") == feedback_filter]
    
    if start_date:
        logs = [l for l in logs if l.get("created_at", "") >= start_date]
    
    if end_date:
        logs = [l for l in logs if l.get("created_at", "") <= end_date]
    
    # 정렬 (최신순)
    logs.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    
    # 페이징
    total = len(logs)
    start = (page - 1) * size
    end = start + size
    
    return {
        "logs": logs[start:end],
        "total": total,
        "page": page,
        "size": size,
        "pages": (total + size - 1) // size
    }


async def get_feedback_stats() -> Dict[str, Any]:
    """
    피드백 통계 조회
    
    Returns:
        통계 정보
    """
    # 간단한 구현 - 실제로는 별도 집계 테이블 권장
    return {
        "total_conversations": 0,
        "total_feedback": 0,
        "likes": 0,
        "dislikes": 0,
        "like_ratio": 0.0
    }


async def delete_old_logs(days: int = 90) -> int:
    """
    오래된 로그 삭제
    
    Args:
        days: 보존 기간 (일)
    
    Returns:
        삭제된 로그 수
    """
    # Redis TTL로 자동 만료되므로 별도 삭제 불필요
    # 필요시 구현
    return 0
