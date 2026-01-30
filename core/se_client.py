"""Elasticsearch 클라이언트

하이브리드 검색 (키워드 + 벡터)을 담당합니다.
"""
from typing import Optional, List, Dict, Any
from elasticsearch import AsyncElasticsearch

# ES 클라이언트 (런타임에 초기화)
_es_client: Optional[AsyncElasticsearch] = None


async def init_es():
    """Elasticsearch 클라이언트 초기화"""
    global _es_client
    
    if _es_client is not None:
        return _es_client
    
    try:
        from config.settings import get_settings
        
        settings = get_settings()
        es = settings.elasticsearch
        
        # 인증 설정
        auth = None
        if es.user and es.password:
            auth = (es.user, es.password)
        
        _es_client = AsyncElasticsearch(
            hosts=[es.host],
            basic_auth=auth,
            verify_certs=es.verify_certs,
            request_timeout=es.request_timeout,
        )
        
        # 연결 테스트
        info = await _es_client.info()
        print(f"[ES] Connected to Elasticsearch {info['version']['number']}")
        
        return _es_client
        
    except Exception as e:
        print(f"[ERROR] Elasticsearch init failed: {e}")
        raise


async def get_es():
    """ES 클라이언트 가져오기"""
    global _es_client
    if _es_client is None:
        await init_es()
    return _es_client


async def search_hybrid(
    index: str,
    query_text: str,
    query_vector: Optional[List[float]] = None,
    size: int = 5,
    vector_weight: float = 0.6,
    keyword_weight: float = 0.4,
) -> List[Dict[str, Any]]:
    """
    하이브리드 검색 (키워드 + 벡터)
    
    Args:
        index: 인덱스명
        query_text: 검색 텍스트
        query_vector: 검색 벡터 (optional)
        size: 결과 수
        vector_weight: 벡터 검색 가중치
        keyword_weight: 키워드 검색 가중치
    
    Returns:
        검색 결과 리스트
    """
    client = await get_es()
    
    # 키워드 검색 쿼리
    keyword_query = {
        "multi_match": {
            "query": query_text,
            "fields": ["question^2", "answer", "content", "title"],
            "type": "best_fields",
            "fuzziness": "AUTO"
        }
    }
    
    # 벡터 검색 쿼리 (있는 경우)
    if query_vector:
        # RRF (Reciprocal Rank Fusion) 기반 하이브리드
        query = {
            "bool": {
                "should": [
                    # 키워드 매칭
                    {
                        "bool": {
                            "must": keyword_query,
                            "boost": keyword_weight
                        }
                    },
                    # 벡터 유사도
                    {
                        "script_score": {
                            "query": {"match_all": {}},
                            "script": {
                                "source": f"cosineSimilarity(params.query_vector, 'embedding') + 1.0",
                                "params": {"query_vector": query_vector}
                            },
                            "boost": vector_weight
                        }
                    }
                ]
            }
        }
    else:
        # 키워드만
        query = keyword_query
    
    try:
        response = await client.search(
            index=index,
            query=query,
            size=size,
            _source=True
        )
        
        return response["hits"]["hits"]
        
    except Exception as e:
        print(f"[ERROR] Hybrid search failed: {e}")
        return []


async def search_sql_examples_async(
    query_vector: List[float],
    top_k: int = 5
) -> List[Dict[str, str]]:
    """
    SQL 예제 검색 (벡터 유사도 기반)
    
    Args:
        query_vector: 검색 벡터
        top_k: 결과 수
    
    Returns:
        유사한 SQL 예제 리스트
    """
    client = await get_es()
    index = "binzib_sql_examples"
    
    query = {
        "script_score": {
            "query": {"match_all": {}},
            "script": {
                "source": "cosineSimilarity(params.query_vector, 'embedding') + 1.0",
                "params": {"query_vector": query_vector}
            }
        }
    }
    
    try:
        response = await client.search(
            index=index,
            query=query,
            size=top_k,
            _source=["question", "sql"]
        )
        
        examples = []
        for hit in response["hits"]["hits"]:
            src = hit["_source"]
            examples.append({
                "question": src.get("question", ""),
                "sql": src.get("sql", "")
            })
        
        return examples
        
    except Exception as e:
        print(f"[ERROR] SQL examples search failed: {e}")
        return []


async def search_documents_async(
    index: str,
    query_vector: List[float],
    size: int = 5
) -> List[Dict[str, Any]]:
    """
    문서 검색 (벡터 기반)
    
    Args:
        index: 인덱스명
        query_vector: 검색 벡터
        size: 결과 수
    
    Returns:
        검색 결과 리스트
    """
    client = await get_es()
    
    query = {
        "script_score": {
            "query": {"match_all": {}},
            "script": {
                "source": "cosineSimilarity(params.query_vector, 'embedding') + 1.0",
                "params": {"query_vector": query_vector}
            }
        }
    }
    
    try:
        response = await client.search(
            index=index,
            query=query,
            size=size,
            _source=True
        )
        
        return response["hits"]["hits"]
        
    except Exception as e:
        print(f"[ERROR] Document search failed: {e}")
        return []


def check_connection() -> bool:
    """ES 연결 상태 확인"""
    try:
        from elasticsearch import Elasticsearch
        from config.settings import get_settings
        
        settings = get_settings()
        es = settings.elasticsearch
        
        auth = None
        if es.user and es.password:
            auth = (es.user, es.password)
        
        client = Elasticsearch(
            hosts=[es.host],
            basic_auth=auth,
            verify_certs=es.verify_certs,
            request_timeout=5
        )
        
        return client.ping()
        
    except Exception:
        return False


async def close_es():
    """ES 클라이언트 종료"""
    global _es_client
    if _es_client is not None:
        await _es_client.close()
        _es_client = None
        print("[ES] Client closed")
