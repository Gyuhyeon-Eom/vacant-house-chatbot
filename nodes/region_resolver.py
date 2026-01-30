"""지역 해석 노드

추출된 지역 정보를 DB에서 검증하고 코드로 변환하는 LangGraph 노드입니다.
"""
from typing import Dict, Any, List, Optional
from graph.state import ChatState
from prompts.templates import generate_disambiguation_message

# 광역권 매핑
METRO_AREA_MAP = {
    "수도권": ["서울특별시", "경기도", "인천광역시"],
    "영남권": ["부산광역시", "대구광역시", "울산광역시", "경상남도", "경상북도"],
    "호남권": ["광주광역시", "전라남도", "전북특별자치도", "전라북도"],
    "충청권": ["대전광역시", "세종특별자치시", "충청남도", "충청북도"],
}

# 시도 약칭 매핑
SIDO_ALIAS = {
    "경남": "경상남도",
    "경북": "경상북도",
    "전남": "전라남도",
    "전북": "전북특별자치도",
    "충남": "충청남도",
    "충북": "충청북도",
    "강원": "강원특별자치도",
    "제주": "제주특별자치도",
    "서울": "서울특별시",
    "부산": "부산광역시",
    "대구": "대구광역시",
    "인천": "인천광역시",
    "광주": "광주광역시",
    "대전": "대전광역시",
    "울산": "울산광역시",
    "세종": "세종특별자치시",
    "경기": "경기도",
}


async def resolve_region_node(state: ChatState) -> Dict[str, Any]:
    """
    지역 해석 노드
    
    조건에서 추출된 지역 정보를 DB에서 검증하고 
    지역 코드로 변환합니다.
    
    중복 지역이 발견되면 재질의 상태로 전환합니다.
    """
    conditions = state.get("conditions", {})
    region = conditions.get("region", {})
    session_id = state.get("session_id")
    
    sido = region.get("sido")
    sigungu = region.get("sigungu")
    region_name = region.get("name")
    
    # 전국 검색
    NATIONWIDE = ["전국", "전체", "모든지역", "전부"]
    if region_name in NATIONWIDE:
        return {
            "conditions": conditions,
            "region_resolved": True
        }
    
    # 시도 약칭 변환
    if region_name and region_name in SIDO_ALIAS:
        sido = SIDO_ALIAS[region_name]
        region_name = None
    
    # 광역권 처리
    if region_name and region_name in METRO_AREA_MAP:
        sido_list = METRO_AREA_MAP[region_name]
        conditions["sido_list"] = sido_list
        conditions["is_multi"] = True
        return {
            "conditions": conditions,
            "region_resolved": True
        }
    
    # DB에서 지역 검색
    region_result = {}
    
    if sido and sigungu:
        region_result = await _get_region_code(sido=sido, sigungu=sigungu)
    elif sido or sigungu:
        region_result = await _get_region_code(sido=sido, sigungu=sigungu)
    elif region_name:
        region_result = await _get_region_code_direct(region_name)
    
    if not region_result:
        return {
            "conditions": conditions,
            "region_resolved": True
        }
    
    # 중복 지역 (재질의 필요)
    if region_result.get("error") == "disambiguation":
        candidates = region_result.get("candidates", [])
        answer = generate_disambiguation_message(candidates)
        
        return {
            "query_type": "재질의",
            "answer": answer,
            "disambiguation_candidates": candidates,
            "route": "end"  # 워크플로우 종료
        }
    
    # 지역 정보 업데이트
    if region_result.get("is_multi") and region_result.get("sido_list"):
        conditions["sido_list"] = region_result["sido_list"]
        conditions["is_multi"] = True
    
    elif region_result.get("emd"):
        conditions["sido"] = region_result.get("sido")
        conditions["sigungu"] = region_result.get("sigungu")
        conditions["emd"] = region_result["emd"]
    
    elif region_result.get("code"):
        conditions["region_code"] = region_result["code"]
        conditions["is_sido"] = region_result.get("is_sido", False)
        conditions["sido"] = region_result.get("sido") or ""
        conditions["sigungu"] = region_result.get("sigungu") or ""
        conditions["region"] = {
            "name": region_result.get("name", ""),
            "sido": region_result.get("sido") or "",
            "sigungu": region_result.get("sigungu") or ""
        }
    
    elif region_result.get("error"):
        # 지역을 찾을 수 없음
        sido_str = conditions.get("sido") or ""
        sigungu_str = conditions.get("sigungu") or ""
        region_name_str = f"{sido_str} {sigungu_str}".strip() or "해당 지역"
        
        return {
            "answer": f"{region_name_str}에는 현재 등록된 매물이 없습니다.",
            "data": [],
            "conditions": conditions,
            "route": "generate_response"
        }
    
    return {
        "conditions": conditions,
        "region_resolved": True
    }


async def _get_region_code(
    sido: Optional[str] = None,
    sigungu: Optional[str] = None
) -> Dict[str, Any]:
    """지역 코드 조회"""
    from core.database import execute_query_async
    
    # 조건 구성
    where_parts = []
    
    if sido:
        # 시도 약칭 변환
        sido_full = SIDO_ALIAS.get(sido, sido)
        where_parts.append(f"AS1 = '{sido_full}'")
    
    if sigungu:
        # 시군구 조건 (부분 일치 포함)
        where_parts.append(f"(AS2 = '{sigungu}' OR AS2 LIKE '%{sigungu}%')")
    
    if not where_parts:
        return {}
    
    sql = f"""
        SELECT DISTINCT REG, EUB, AS1, AS2, AS3, AS4, NAME
        FROM PUBLICS.BJDHIST
        WHERE {' AND '.join(where_parts)}
        ORDER BY AS1, AS2
        FETCH FIRST 20 ROWS ONLY
    """
    
    try:
        rows = await execute_query_async(sql)
        
        if not rows:
            return {"error": "지역을 찾을 수 없습니다"}
        
        # 단일 결과
        if len(rows) == 1 or (sido and sigungu):
            row = rows[0]
            return {
                "code": row.get("REG"),
                "sido": row.get("AS1"),
                "sigungu": row.get("AS2"),
                "name": f"{row.get('AS1', '')} {row.get('AS2', '')}".strip(),
                "is_sido": not sigungu
            }
        
        # 복수 결과 (재질의 필요)
        candidates = [
            {
                "sido": r.get("AS1"),
                "sigungu": r.get("AS2"),
                "emd": r.get("AS3")
            }
            for r in rows
        ]
        
        # 같은 시도 내에서 시군구만 다른 경우
        unique_sigungu = set(r.get("AS2") for r in rows)
        if len(unique_sigungu) > 1:
            return {
                "error": "disambiguation",
                "candidates": candidates
            }
        
        # 같은 시군구면 첫 번째 결과 반환
        row = rows[0]
        return {
            "code": row.get("REG"),
            "sido": row.get("AS1"),
            "sigungu": row.get("AS2"),
            "name": f"{row.get('AS1', '')} {row.get('AS2', '')}".strip()
        }
        
    except Exception as e:
        print(f"[ERROR] Region lookup failed: {e}")
        return {"error": str(e)}


async def _get_region_code_direct(region_name: str) -> Dict[str, Any]:
    """지역명으로 직접 검색"""
    from core.database import execute_query_async
    
    # 시도 약칭 체크
    if region_name in SIDO_ALIAS:
        sido_full = SIDO_ALIAS[region_name]
        return await _get_region_code(sido=sido_full)
    
    sql = f"""
        SELECT DISTINCT REG, EUB, AS1, AS2, AS3, AS4, NAME
        FROM PUBLICS.BJDHIST
        WHERE AS1 LIKE '%{region_name}%'
           OR AS2 LIKE '%{region_name}%'
           OR AS3 LIKE '%{region_name}%'
           OR NAME LIKE '%{region_name}%'
        ORDER BY AS1, AS2
        FETCH FIRST 20 ROWS ONLY
    """
    
    try:
        rows = await execute_query_async(sql)
        
        if not rows:
            return {"error": "지역을 찾을 수 없습니다"}
        
        # 동명이인 체크
        unique_locations = {}
        for r in rows:
            key = f"{r.get('AS1')}_{r.get('AS2')}"
            if key not in unique_locations:
                unique_locations[key] = r
        
        if len(unique_locations) == 1:
            row = list(unique_locations.values())[0]
            return {
                "code": row.get("REG"),
                "sido": row.get("AS1"),
                "sigungu": row.get("AS2"),
                "name": f"{row.get('AS1', '')} {row.get('AS2', '')}".strip()
            }
        
        # 복수 결과
        candidates = [
            {
                "sido": r.get("AS1"),
                "sigungu": r.get("AS2"),
                "emd": r.get("AS3")
            }
            for r in unique_locations.values()
        ]
        
        return {
            "error": "disambiguation",
            "candidates": candidates
        }
        
    except Exception as e:
        print(f"[ERROR] Region direct lookup failed: {e}")
        return {"error": str(e)}
