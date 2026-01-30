"""SQL 생성 노드

검색 조건을 기반으로 Oracle SQL을 생성하는 LangGraph 노드입니다.
"""
from typing import Dict, Any, Optional, List
import hashlib
from graph.state import ChatState
from chains.llm_chains import get_chain_factory
from core.cache import cache_get_async, cache_set_async

CACHE_TTL = 3600  # 1시간


async def generate_sql_node(state: ChatState) -> Dict[str, Any]:
    """
    SQL 생성 노드
    
    조건을 기반으로 Oracle SQL을 생성합니다.
    Few-shot 예제를 활용합니다.
    """
    question = state["question"]
    conditions = state.get("conditions", {})
    context = state.get("context", "")
    
    # 캐시 확인
    q_hash = hashlib.md5(question.encode()).hexdigest()[:12]
    c_hash = hashlib.md5(str(conditions).encode()).hexdigest()[:12]
    cache_key = f"sql:{q_hash}:{c_hash}"
    
    cached = await cache_get_async(cache_key)
    if cached and cached.get("sql"):
        return {"sql": cached["sql"]}
    
    # 지역 조건 절 생성
    region_clause = _build_region_clause(conditions)
    
    # Few-shot 예제 조회
    few_shot_examples = await _get_similar_examples(question)
    
    # 체인 실행
    factory = get_chain_factory()
    chain = factory.create_sql_chain()
    
    try:
        result = await chain.ainvoke({
            "question": question,
            "conditions": conditions,
            "region_clause": region_clause,
            "few_shot_examples": few_shot_examples
        })
    except Exception as e:
        print(f"[ERROR] SQL generation failed: {e}")
        return {"sql": None, "error": str(e)}
    
    sql = result.get("sql")
    error = result.get("error")
    
    if error or not sql:
        return {"sql": None, "error": error or "SQL 생성 실패"}
    
    # 캐시 저장
    await cache_set_async(cache_key, {"sql": sql}, ttl=CACHE_TTL)
    
    return {"sql": sql}


def _build_region_clause(conditions: Dict[str, Any]) -> str:
    """지역 조건 SQL 절 생성"""
    parts = []
    
    # 다중 시도
    if conditions.get("is_multi") and conditions.get("sido_list"):
        sido_list = conditions["sido_list"]
        sido_in = ", ".join([f"'{s}'" for s in sido_list])
        return f"PB.AS1 IN ({sido_in})"
    
    # 읍면동 검색
    if conditions.get("emd"):
        if conditions.get("sido"):
            parts.append(f"PB.AS1 = '{conditions['sido']}'")
        if conditions.get("sigungu"):
            parts.append(f"PB.AS2 = '{conditions['sigungu']}'")
        
        emd = conditions["emd"]
        emd_clause = (
            f"(PB.AS3 LIKE '%{emd}%' OR PB.AS4 LIKE '%{emd}%' "
            f"OR PB.NAME LIKE '%{emd}%' OR PB.NAME2 LIKE '%{emd}%')"
        )
        parts.append(emd_clause)
        return " AND ".join(parts)
    
    # 시군구 검색
    if conditions.get("sigungu"):
        if conditions.get("sido"):
            parts.append(f"PB.AS1 = '{conditions['sido']}'")
        parts.append(f"PB.AS2 = '{conditions['sigungu']}'")
        return " AND ".join(parts)
    
    # 시도 검색
    if conditions.get("sido"):
        return f"PB.AS1 = '{conditions['sido']}'"
    
    # 지역 코드 검색
    if conditions.get("region_code"):
        code = conditions["region_code"]
        if conditions.get("is_sido"):
            return f"PB.REG LIKE '{code}%'"
        return f"PB.REG = '{code}'"
    
    return ""


async def _get_similar_examples(question: str, top_k: int = 5) -> str:
    """유사한 SQL 예제 조회"""
    try:
        from core.embedder import embed_text_async
        from core.se_client import search_sql_examples_async
        
        # 임베딩 생성
        embedding = await embed_text_async(question)
        
        # 유사 예제 검색
        examples = await search_sql_examples_async(embedding, top_k=top_k)
        
        if not examples:
            return ""
        
        # 포맷팅
        lines = []
        for i, ex in enumerate(examples, 1):
            lines.append(f"### 예시 {i}: {ex['question']}")
            lines.append(f"```sql\n{ex['sql']}\n```")
        
        return "\n".join(lines)
        
    except Exception as e:
        print(f"[WARN] Similar examples search failed: {e}")
        return ""


async def search_properties_node(state: ChatState) -> Dict[str, Any]:
    """
    매물 검색 노드
    
    생성된 SQL로 DB를 검색합니다.
    """
    sql = state.get("sql")
    
    if not sql:
        return {
            "data": [],
            "error": "SQL이 없습니다"
        }
    
    from core.database import execute_query_async
    
    # 행 제한 추가
    sql = _ensure_limit(sql, limit=100)
    
    try:
        rows = await execute_query_async(sql)
        
        if not rows:
            return {"data": [], "search_result": {"count": 0}}
        
        # 사진/링크 추가 조회
        sls_ids = [r.get("SLS_ID") for r in rows if r.get("SLS_ID")]
        
        if sls_ids:
            photos, links = await _get_media(sls_ids)
            
            for row in rows:
                sid = row.get("SLS_ID")
                if sid:
                    row["photos"] = photos.get(sid, [])
                    row["links"] = links.get(sid, [])
        
        return {
            "data": rows,
            "search_result": {
                "count": len(rows),
                "columns": list(rows[0].keys()) if rows else []
            }
        }
        
    except Exception as e:
        print(f"[ERROR] Property search failed: {e}")
        return {"data": [], "error": str(e)}


def _ensure_limit(sql: str, limit: int = 100) -> str:
    """SQL에 행 제한 추가"""
    sql_upper = sql.upper()
    
    if "FETCH FIRST" in sql_upper or "ROWNUM" in sql_upper:
        return sql
    if "GROUP BY" in sql_upper:
        return sql
    
    return f"{sql} FETCH FIRST {limit} ROWS ONLY"


async def _get_media(sls_ids: List[int]) -> tuple:
    """사진/링크 조회"""
    from core.database import execute_query_async
    import asyncio
    
    ids_str = ",".join(map(str, sls_ids))
    
    # 사진 조회
    photo_sql = f"""
        SELECT SLS_ID, STRG_URL
        FROM BIS_WEB.SLS_PHOTO
        WHERE SLS_ID IN ({ids_str})
        ORDER BY SLS_ID, SLS_PHOTO_ID 
    """
    
    # 링크 조회
    link_sql = f"""
        SELECT SLS_ID, LINK_SITE, LINK_ADDR
        FROM BIS_WEB.SLS_SITE_LINK
        WHERE SLS_ID IN ({ids_str})
        ORDER BY SLS_ID
    """
    
    try:
        photo_rows, link_rows = await asyncio.gather(
            execute_query_async(photo_sql),
            execute_query_async(link_sql)
        )
        
        # 사진 그룹화
        photos = {}
        for row in (photo_rows or []):
            sid = row.get("SLS_ID")
            url = row.get("STRG_URL")
            if sid and url:
                if sid not in photos:
                    photos[sid] = []
                photos[sid].append(url)
        
        # 링크 그룹화
        links = {}
        for row in (link_rows or []):
            sid = row.get("SLS_ID")
            link = row.get("LINK_ADDR")
            if sid and link:
                if sid not in links:
                    links[sid] = []
                links[sid].append(link)
        
        return photos, links
        
    except Exception as e:
        print(f"[ERROR] Media fetch failed: {e}")
        return {}, {}
