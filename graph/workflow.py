"""LangGraph 워크플로우 정의

빈집 챗봇의 전체 워크플로우를 StateGraph로 정의합니다.
"""
from typing import Dict, Any, Optional, Literal
from langgraph.graph import StateGraph, END

from graph.state import ChatState
from nodes.classifier import classify_node, route_by_query_type
from nodes.extractor import extract_conditions_node
from nodes.region_resolver import resolve_region_node
from nodes.sql_generator import generate_sql_node, search_properties_node
from nodes.rag_search import search_policy_node, search_knowledge_node, general_chat_node
from nodes.response_generator import generate_response_node


def create_chat_workflow() -> StateGraph:
    """
    챗봇 워크플로우 생성
    
    노드 흐름:
    1. 분류 (classify)
    2. 조건부 분기:
       - 매물검색/통계 → 조건추출 → 지역해석 → SQL생성 → 검색 → 응답생성
       - 정책고시 → RAG 검색 (정책)
       - 기본지식정보 → RAG 검색 (QnA)
       - 일반대화 → 일반 대화 응답
    3. 응답 반환
    """
    
    # StateGraph 생성
    workflow = StateGraph(ChatState)
    
    # === 노드 추가 ===
    
    # 1. 분류 노드
    workflow.add_node("classify", classify_node)
    
    # 2. 조건 추출 노드
    workflow.add_node("extract_conditions", extract_conditions_node)
    
    # 3. 지역 해석 노드
    workflow.add_node("resolve_region", resolve_region_node)
    
    # 4. SQL 생성 노드
    workflow.add_node("generate_sql", generate_sql_node)
    
    # 5. 검색 노드
    workflow.add_node("search_properties", search_properties_node)
    
    # 6. 응답 생성 노드
    workflow.add_node("generate_response", generate_response_node)
    
    # 7. RAG 노드들
    workflow.add_node("search_policy", search_policy_node)
    workflow.add_node("search_knowledge", search_knowledge_node)
    workflow.add_node("general_chat", general_chat_node)
    
    # === 엣지 정의 ===
    
    # 시작점 → 분류
    workflow.set_entry_point("classify")
    
    # 분류 → 조건부 분기
    workflow.add_conditional_edges(
        "classify",
        _route_after_classification,
        {
            "extract_conditions": "extract_conditions",
            "search_policy": "search_policy",
            "search_knowledge": "search_knowledge",
            "general_chat": "general_chat",
        }
    )
    
    # 조건 추출 → 지역 해석
    workflow.add_edge("extract_conditions", "resolve_region")
    
    # 지역 해석 → 조건부 분기 (재질의 또는 SQL 생성)
    workflow.add_conditional_edges(
        "resolve_region",
        _route_after_region,
        {
            "generate_sql": "generate_sql",
            "generate_response": "generate_response",
            "end": END,
        }
    )
    
    # SQL 생성 → 검색
    workflow.add_edge("generate_sql", "search_properties")
    
    # 검색 → 응답 생성
    workflow.add_edge("search_properties", "generate_response")
    
    # 응답 생성 → 종료
    workflow.add_edge("generate_response", END)
    
    # RAG 노드들 → 종료
    workflow.add_edge("search_policy", END)
    workflow.add_edge("search_knowledge", END)
    workflow.add_edge("general_chat", END)
    
    return workflow


def _route_after_classification(state: ChatState) -> str:
    """분류 후 라우팅"""
    query_type = state.get("query_type", "매물검색")
    
    routing_map = {
        "매물검색": "extract_conditions",
        "통계": "extract_conditions",
        "정책고시": "search_policy",
        "기본지식정보": "search_knowledge",
        "일반대화": "general_chat",
        "ambiguous": "extract_conditions",
        "재질의": "extract_conditions",
    }
    
    return routing_map.get(query_type, "extract_conditions")


def _route_after_region(state: ChatState) -> str:
    """지역 해석 후 라우팅"""
    # 명시적 라우트가 있으면 사용
    if state.get("route"):
        return state["route"]
    
    # 재질의 필요
    if state.get("query_type") == "재질의":
        return "end"
    
    # 에러 발생
    if state.get("error"):
        return "generate_response"
    
    # 기본: SQL 생성으로
    return "generate_sql"


# === 워크플로우 컴파일 및 실행 ===

_compiled_workflow = None


def get_compiled_workflow():
    """컴파일된 워크플로우 싱글톤"""
    global _compiled_workflow
    
    if _compiled_workflow is None:
        workflow = create_chat_workflow()
        _compiled_workflow = workflow.compile()
    
    return _compiled_workflow


async def process_query(
    question: str,
    session_id: Optional[str] = None,
    context: str = "",
    previous_conditions: Optional[Dict[str, Any]] = None,
    previous_query_type: Optional[str] = None,
    history: Optional[list] = None,
    pending_clarification: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    질의 처리 메인 함수
    
    LangGraph 워크플로우를 실행하고 결과를 반환합니다.
    
    Args:
        question: 사용자 질문
        session_id: 세션 ID
        context: 이전 대화 컨텍스트
        previous_conditions: 이전 검색 조건
        previous_query_type: 이전 질의 유형
        history: 대화 히스토리
        pending_clarification: 재질의 상태
    
    Returns:
        처리 결과 딕셔너리
    """
    # 초기 상태 구성
    initial_state: ChatState = {
        "question": question,
        "session_id": session_id,
        "context": context,
        "previous_conditions": previous_conditions,
        "previous_query_type": previous_query_type,
        "history": history or [],
        "pending_clarification": pending_clarification,
    }
    
    # 워크플로우 실행
    workflow = get_compiled_workflow()
    
    try:
        result = await workflow.ainvoke(initial_state)
    except Exception as e:
        print(f"[ERROR] Workflow execution failed: {e}")
        return {
            "success": False,
            "error": str(e),
            "answer": "처리 중 오류가 발생했습니다."
        }
    
    # 결과 포맷
    query_type = result.get("query_type", "매물검색")
    
    return {
        "success": True,
        "types": [query_type],
        "type": query_type,
        "answer": result.get("answer", ""),
        "data": result.get("data"),
        "sql": result.get("sql"),
        "conditions": result.get("conditions"),
        "sources": result.get("sources"),
        "error": result.get("error"),
        "answers": [{
            "type": query_type,
            "answer": result.get("answer", ""),
            "data": result.get("data"),
            "sources": result.get("sources"),
        }]
    }


async def process_query_with_session(
    question: str,
    session_id: str
) -> Dict[str, Any]:
    """
    세션과 함께 질의 처리
    
    세션에서 컨텍스트를 로드하고, 결과를 세션에 저장합니다.
    """
    from services.session import (
        get_session, update_session, 
        add_to_history, build_history_context
    )
    
    # 세션 로드
    session = await get_session(session_id) if session_id else {}
    context = session.get("context", "")
    previous_conditions = session.get("conditions")
    previous_query_type = session.get("query_type")
    history = session.get("history", [])
    pending_clarification = session.get("pending_clarification")
    
    # 히스토리 컨텍스트 구성
    history_context = build_history_context(history)
    if history_context:
        context = f"{history_context}\n{context}" if context else history_context
    
    # 재질의 처리
    if pending_clarification:
        # 새 질문인지 확인
        query_keywords = ["빈집", "매물", "정책", "검색", "찾아", "보여", "알려"]
        is_new_query = any(kw in question for kw in query_keywords)
        
        if is_new_query:
            # 새 질문 - 재질의 초기화
            await update_session(session_id, {
                "pending_clarification": None,
                "conditions": None
            })
            pending_clarification = None
        else:
            # 재질의 응답 - 질문 결합
            original_question = pending_clarification.get("original_question", "")
            question = f"{question.strip()} {original_question}"
            previous_conditions = pending_clarification.get("conditions")
            
            await update_session(session_id, {"pending_clarification": None})
    
    # 워크플로우 실행
    result = await process_query(
        question=question,
        session_id=session_id,
        context=context,
        previous_conditions=previous_conditions,
        previous_query_type=previous_query_type,
        history=history,
        pending_clarification=pending_clarification,
    )
    
    # 재질의가 아니면 히스토리 저장
    if result.get("type") != "재질의" and result.get("answer"):
        await add_to_history(
            session_id=session_id,
            question=question,
            answer=result["answer"],
            query_type=result.get("type")
        )
    
    # 조건 저장
    if result.get("conditions"):
        await update_session(
            session_id,
            conditions=result["conditions"],
            query_type=result.get("type")
        )
    
    # 재질의 상태 저장
    if result.get("type") == "재질의":
        await update_session(session_id, pending_clarification={
            "original_query_type": previous_query_type or "매물검색",
            "original_question": question,
            "candidates": result.get("disambiguation_candidates", []),
            "conditions": result.get("conditions")
        })
    
    return result
