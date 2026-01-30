"""API 라우터

FastAPI 엔드포인트 정의
"""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from prometheus_client import Counter, Histogram
from typing import Optional, List, Dict, Any
from pydantic import BaseModel
import time
import json
import asyncio
import re

from graph.workflow import process_query_with_session
from services import (
    clear_session, save_chat_log, save_feedback,
    get_chat_logs, get_feedback_stats, delete_old_logs
)
from services.session import get_history

router = APIRouter()

# 메트릭
REQUEST_COUNT = Counter('chat_requests_total', 'Total chat requests', ['status'])
REQUEST_LATENCY = Histogram('chat_request_latency_seconds', 'Chat request latency')


# === Schemas ===

class ChatRequest(BaseModel):
    question: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    success: bool
    log_id: Optional[str] = None
    types: List[str] = []
    type: str = ""
    answer: str = ""
    message: str = ""
    answers: Optional[List[Dict[str, Any]]] = None
    data: Optional[List[Dict[str, Any]]] = None
    sql: Optional[str] = None
    row_count: int = 0
    sources: Optional[List[Dict[str, Any]]] = None
    error: Optional[str] = None
    execution_time: Optional[float] = None


class FeedbackRequest(BaseModel):
    feedback: str  # like/dislike
    comment: Optional[str] = None


class FeedbackResponse(BaseModel):
    success: bool
    error: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    services: Dict[str, bool]


# === Endpoints ===

@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    채팅 엔드포인트
    
    LangGraph 워크플로우를 실행하고 결과를 반환합니다.
    """
    if not request.session_id:
        raise HTTPException(status_code=400, detail="session_id is required")
    
    session_id = request.session_id
    question = request.question.strip()
    
    if not question:
        raise HTTPException(status_code=400, detail="question is required")
    
    # 입력 검증
    if len(question) > 1000:
        return ChatResponse(
            success=False,
            answer="질문이 너무 깁니다. 1000자 이내로 입력해주세요.",
            error="input_too_long"
        )
    
    start_time = time.time()
    
    try:
        # 워크플로우 실행
        result = await process_query_with_session(
            question=question,
            session_id=session_id
        )
        
        # 타입 매핑
        type_mapping = {
            "매물검색": "property",
            "정책고시": "policy",
            "기본지식정보": "basic_knowledge",
            "통계": "statistics",
            "재질의": "clarification",
            "일반대화": "general"
        }
        
        query_type = result.get("type", "")
        primary_type = type_mapping.get(query_type, query_type)
        
        # 답변 정리
        answer = result.get("answer", "")
        
        # 기본지식은 출처 표시 제거
        if primary_type == "basic_knowledge":
            answer = re.sub(r'\s*\(출처\s*(\[\d+\],?\s*)*\)', '', answer)
            answer = re.sub(r'\[\d+\]', '', answer)
            answer = answer.strip()
        
        # 로그 저장
        log_id = await save_chat_log(
            session_id=session_id,
            question=question,
            answer=answer,
            query_types=result.get("types", []),
            sql=result.get("sql"),
            sources=result.get("sources")
        )
        
        execution_time = time.time() - start_time
        REQUEST_COUNT.labels(status='success').inc()
        REQUEST_LATENCY.observe(execution_time)
        
        return ChatResponse(
            success=True,
            log_id=log_id,
            types=result.get("types", []),
            type=primary_type,
            answer=answer,
            message=answer,
            answers=result.get("answers"),
            data=result.get("data"),
            sql=result.get("sql"),
            row_count=len(result.get("data", []) or []),
            sources=[] if primary_type == "basic_knowledge" else result.get("sources"),
            error=result.get("error"),
            execution_time=execution_time
        )
        
    except Exception as e:
        REQUEST_COUNT.labels(status='error').inc()
        return ChatResponse(
            success=False,
            answer="처리 중 오류가 발생했습니다.",
            error=str(e)
        )


@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    """
    스트리밍 채팅 엔드포인트
    
    Server-Sent Events로 응답을 스트리밍합니다.
    """
    if not request.session_id:
        raise HTTPException(status_code=400, detail="session_id is required")
    
    async def event_generator():
        try:
            # 분류
            yield f"data: {json.dumps({'type': 'status', 'message': '질문 분석 중...'}, ensure_ascii=False)}\n\n"
            
            # 워크플로우 실행 (스트리밍 미지원 시 일반 실행)
            result = await process_query_with_session(
                question=request.question,
                session_id=request.session_id
            )
            
            # 결과 전송
            yield f"data: {json.dumps({'type': 'classification', 'query_type': result.get('type')}, ensure_ascii=False)}\n\n"
            
            if result.get("data"):
                yield f"data: {json.dumps({'type': 'data', 'count': len(result['data']), 'data': result['data'][:20]}, ensure_ascii=False)}\n\n"
            
            # 답변 청크로 전송
            answer = result.get("answer", "")
            for i in range(0, len(answer), 50):
                chunk = answer[i:i+50]
                yield f"data: {json.dumps({'type': 'token', 'content': chunk}, ensure_ascii=False)}\n\n"
                await asyncio.sleep(0.01)
            
            yield f"data: {json.dumps({'type': 'done'}, ensure_ascii=False)}\n\n"
            
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


@router.post("/feedback/{log_id}", response_model=FeedbackResponse)
async def submit_feedback(log_id: str, request: FeedbackRequest):
    """피드백 제출"""
    if request.feedback not in ("like", "dislike"):
        return FeedbackResponse(success=False, error="feedback은 like 또는 dislike")
    
    result = await save_feedback(log_id, request.feedback, request.comment)
    return FeedbackResponse(success=result)


@router.get("/history/{session_id}")
async def get_chat_history(session_id: str):
    """대화 히스토리 조회"""
    history = await get_history(session_id)
    return {
        "success": True,
        "session_id": session_id,
        "history": history,
        "count": len(history)
    }


@router.delete("/session/{session_id}")
async def clear_user_session(session_id: str):
    """세션 삭제"""
    await clear_session(session_id)
    return {"success": True, "message": "세션이 삭제되었습니다."}


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """헬스 체크"""
    from core.database import check_connection as check_db
    from core.se_client import check_connection as check_es
    from core.cache import check_connection as check_redis
    from core.embedder import check_connection as check_triton
    
    services = {
        "oracle": check_db(),
        "elasticsearch": check_es(),
        "redis": check_redis(),
        "triton": check_triton()
    }
    
    return HealthResponse(
        status="ok" if all(services.values()) else "degraded",
        services=services
    )


@router.get("/admin/logs")
async def get_logs(
    session_id: Optional[str] = None,
    feedback: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    page: int = 1,
    size: int = 20
):
    """관리자 로그 조회"""
    return await get_chat_logs(
        session_id=session_id,
        feedback_filter=feedback,
        start_date=start_date,
        end_date=end_date,
        page=page,
        size=size
    )


@router.get("/admin/stats")
async def get_stats():
    """관리자 통계 조회"""
    return await get_feedback_stats()


@router.delete("/admin/logs/cleanup")
async def cleanup_old_logs(days: int = 90):
    """오래된 로그 정리"""
    deleted = await delete_old_logs(days)
    return {"deleted": deleted}
