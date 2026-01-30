"""분류 노드

사용자 질문을 분류하는 LangGraph 노드입니다.
"""
from typing import Dict, Any, Optional
import hashlib
from graph.state import ChatState
from chains.llm_chains import get_chain_factory
from core.cache import cache_get_async, cache_set_async

CACHE_TTL = 86400  # 24시간


async def classify_node(state: ChatState) -> Dict[str, Any]:
    """
    질의 분류 노드
    
    Args:
        state: 현재 상태 (question, context 필요)
    
    Returns:
        업데이트할 상태 (classification, query_type)
    """
    question = state["question"]
    context = state.get("context", "")
    previous_query_type = state.get("previous_query_type")
    pending = state.get("pending_clarification")
    
    # 재질의 처리 중이면 이전 타입 유지
    if pending:
        original_type = pending.get("original_query_type")
        if len(question.strip()) <= 10:
            return {
                "classification": {"types": [original_type], "primary": original_type, "reason": "재질의 응답"},
                "query_type": original_type
            }
    
    # 캐시 확인
    cache_key = f"cls:{hashlib.md5(question.encode()).hexdigest()[:16]}"
    cached = await cache_get_async(cache_key)
    if cached:
        return {
            "classification": cached,
            "query_type": cached.get("primary", cached.get("types", ["매물검색"])[0])
        }
    
    # 체인 실행
    factory = get_chain_factory()
    chain = factory.create_classification_chain()
    
    try:
        result = await chain.ainvoke({
            "question": question,
            "context": context
        })
    except Exception as e:
        print(f"[ERROR] Classification failed: {e}")
        result = _fallback_classify(question)
    
    # 이전 컨텍스트 고려
    types = result.get("types", ["매물검색"])
    
    if previous_query_type and types[0] in ["ambiguous", "기본지식정보"]:
        # 이전 타입이 있고 현재가 애매하면 이전 타입 유지
        types = [previous_query_type]
        result["types"] = types
        result["primary"] = previous_query_type
    
    # 캐시 저장
    if "ambiguous" not in types:
        await cache_set_async(cache_key, result, ttl=CACHE_TTL)
    
    return {
        "classification": result,
        "query_type": result.get("primary", types[0])
    }


def _fallback_classify(question: str) -> Dict[str, Any]:
    """폴백 분류 (키워드 기반)"""
    q = question.lower()
    types = []
    
    # 키워드 기반 분류
    if any(kw in q for kw in ["매물", "찾아", "보여", "검색", "조회", "저가", "싼"]):
        types.append("매물검색")
    elif any(kw in q for kw in ["군", "시", "구"]) and "빈집" in q:
        types.append("매물검색")
    
    if any(kw in q for kw in ["정책", "지원", "보조금", "사업", "고시"]):
        types.append("정책고시")
    
    if any(kw in q for kw in ["뭐야", "무엇", "란", "정의", "의미"]):
        types.append("기본지식정보")
    
    if any(kw in q for kw in ["몇 개", "몇개", "평균", "합계", "통계"]):
        types.append("통계")
    
    if any(kw in q for kw in ["안녕", "고마워", "이름"]):
        types.append("일반대화")
    
    if not types:
        types = ["매물검색"]
    
    return {
        "types": types,
        "primary": types[0],
        "reason": "fallback"
    }


def route_by_query_type(state: ChatState) -> str:
    """
    분류 결과에 따라 라우팅
    
    Returns:
        다음 노드 이름
    """
    query_type = state.get("query_type", "매물검색")
    
    routing_map = {
        "매물검색": "extract_conditions",
        "통계": "extract_conditions",
        "정책고시": "search_policy",
        "기본지식정보": "search_knowledge",
        "일반대화": "general_chat",
        "ambiguous": "extract_conditions",  # 일단 조건 추출 시도
    }
    
    return routing_map.get(query_type, "extract_conditions")
