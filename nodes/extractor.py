"""조건 추출 노드

사용자 질문에서 검색 조건을 추출하는 LangGraph 노드입니다.
"""
from typing import Dict, Any, Optional
import hashlib
from graph.state import ChatState, SearchConditions
from chains.llm_chains import get_chain_factory
from core.cache import cache_get_async, cache_set_async

CACHE_TTL = 3600  # 1시간


async def extract_conditions_node(state: ChatState) -> Dict[str, Any]:
    """
    조건 추출 노드
    
    Args:
        state: 현재 상태 (question, context, previous_conditions 필요)
    
    Returns:
        업데이트할 상태 (conditions)
    """
    question = state["question"]
    context = state.get("context", "")
    previous = state.get("previous_conditions")
    
    # 캐시 확인
    q_hash = hashlib.md5(question.encode()).hexdigest()[:12]
    p_hash = hashlib.md5(str(previous).encode()).hexdigest()[:12]
    cache_key = f"ext:{q_hash}:{p_hash}"
    
    cached = await cache_get_async(cache_key)
    if cached:
        return {"conditions": cached}
    
    # 체인 실행
    factory = get_chain_factory()
    chain = factory.create_extraction_chain()
    
    try:
        conditions = await chain.ainvoke({
            "question": question,
            "context": context,
            "previous_conditions": previous
        })
    except Exception as e:
        print(f"[ERROR] Extraction failed: {e}")
        conditions = _get_default_conditions()
    
    # 이전 조건과 병합
    conditions = _merge_with_previous(conditions, previous)
    
    # 캐시 저장
    await cache_set_async(cache_key, conditions, ttl=CACHE_TTL)
    
    return {"conditions": conditions}


def _get_default_conditions() -> SearchConditions:
    """기본 조건"""
    return {
        "region": {"name": None, "sido": None, "sigungu": None},
        "price": {"min": None, "max": None},
        "house_type": None,
        "deal_type": None,
        "order_by": None,
        "limit": None
    }


def _merge_with_previous(
    conditions: Dict[str, Any],
    previous: Optional[Dict[str, Any]]
) -> Dict[str, Any]:
    """이전 조건과 병합"""
    if not previous:
        return conditions
    
    # 지역 정보가 없으면 이전 것 사용
    region = conditions.get("region", {})
    if not region.get("name"):
        if region.get("sido") is None:
            region["sido"] = previous.get("region", {}).get("sido")
        if region.get("sigungu") is None:
            region["sigungu"] = previous.get("region", {}).get("sigungu")
        if region.get("name") is None:
            region["name"] = previous.get("region", {}).get("name")
    
    conditions["region"] = region
    
    # 기타 조건도 병합
    if conditions.get("house_type") is None:
        conditions["house_type"] = previous.get("house_type")
    if conditions.get("deal_type") is None:
        conditions["deal_type"] = previous.get("deal_type")
    
    return conditions
