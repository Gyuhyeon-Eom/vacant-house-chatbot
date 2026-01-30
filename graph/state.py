"""LangGraph 상태 정의

빈집 챗봇의 워크플로우 상태를 TypedDict로 정의합니다.
각 노드는 이 상태를 읽고 업데이트합니다.
"""
from typing import TypedDict, Optional, List, Dict, Any, Literal
from dataclasses import dataclass, field


class RegionInfo(TypedDict, total=False):
    """지역 정보"""
    name: Optional[str]
    sido: Optional[str]
    sigungu: Optional[str]
    emd: Optional[str]
    code: Optional[str]
    is_sido: bool


class PriceInfo(TypedDict, total=False):
    """가격 정보"""
    min: Optional[int]
    max: Optional[int]


class SearchConditions(TypedDict, total=False):
    """검색 조건"""
    region: RegionInfo
    price: PriceInfo
    house_type: Optional[List[str]]
    deal_type: Optional[str]
    order_by: Optional[str]
    limit: Optional[int]
    # 추가 필드
    region_code: Optional[str]
    is_sido: bool
    is_multi: bool
    sido_list: Optional[List[str]]


QueryType = Literal[
    "매물검색", "통계", "정책고시", "기본지식정보", 
    "일반대화", "재질의", "ambiguous"
]


class ClassificationResult(TypedDict, total=False):
    """분류 결과"""
    types: List[QueryType]
    primary: QueryType
    reason: str


class Source(TypedDict, total=False):
    """참고 문서 소스"""
    filename: str
    page: Optional[int]
    title: str
    score: float
    text: str
    full_text: str
    minio_path: str
    minio_url: str
    doc_id: str


class ChatState(TypedDict, total=False):
    """
    LangGraph 워크플로우의 전체 상태
    
    각 노드는 이 상태의 일부를 읽고 업데이트합니다.
    """
    # === 입력 ===
    question: str  # 사용자 질문
    session_id: Optional[str]  # 세션 ID
    context: str  # 이전 대화 컨텍스트
    
    # === 세션 관련 ===
    previous_conditions: Optional[SearchConditions]
    previous_query_type: Optional[QueryType]
    history: List[Dict[str, Any]]
    pending_clarification: Optional[Dict[str, Any]]
    
    # === 분류 결과 ===
    classification: ClassificationResult
    query_type: QueryType
    
    # === 조건 추출 결과 ===
    conditions: SearchConditions
    region_resolved: bool
    disambiguation_candidates: Optional[List[Dict[str, Any]]]
    
    # === SQL/검색 결과 ===
    sql: Optional[str]
    search_result: Optional[Dict[str, Any]]
    data: Optional[List[Dict[str, Any]]]
    
    # === RAG 결과 ===
    rag_context: Optional[str]
    sources: Optional[List[Source]]
    
    # === 최종 응답 ===
    answer: str
    answers: List[Dict[str, Any]]
    
    # === 메타 ===
    error: Optional[str]
    trace: Optional[Any]  # Langfuse trace
    
    # === 라우팅 ===
    route: Optional[str]  # 다음 노드 결정용


@dataclass
class ChatContext:
    """
    채팅 컨텍스트 (불변 데이터)
    
    워크플로우 실행 중 변하지 않는 설정/연결 정보를 담습니다.
    """
    session_id: Optional[str] = None
    langfuse_trace: Optional[Any] = None
    enable_cache: bool = True
    enable_trace: bool = True
    max_results: int = 100
    
    # 연결 정보는 런타임에 주입
    db_pool: Optional[Any] = None
    redis_client: Optional[Any] = None
    es_client: Optional[Any] = None
