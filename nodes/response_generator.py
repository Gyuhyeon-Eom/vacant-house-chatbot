"""응답 생성 노드

검색 결과를 바탕으로 자연어 응답을 생성하는 LangGraph 노드입니다.
"""
from typing import Dict, Any, List
from graph.state import ChatState
from chains.llm_chains import get_chain_factory

# 거래유형 매핑
DEAL_TYPE_MAP = {"1": "매매", "2": "전세", "3": "월세", "4": "년세"}


async def generate_response_node(state: ChatState) -> Dict[str, Any]:
    """
    응답 생성 노드
    
    검색 결과를 바탕으로 자연어 응답을 생성합니다.
    query_type에 따라 다른 응답 템플릿을 사용합니다.
    """
    query_type = state.get("query_type", "매물검색")
    data = state.get("data", [])
    conditions = state.get("conditions", {})
    question = state["question"]
    
    # 이미 답변이 있으면 (RAG 결과 등) 그대로 반환
    if state.get("answer"):
        return {}
    
    # 데이터 없음
    if not data:
        region_str = _get_region_str(conditions)
        if query_type == "통계":
            answer = f"{region_str} 지역에는 데이터가 없습니다."
        else:
            answer = f"{region_str} 지역에는 현재 등록된 매물이 없습니다."
        
        return {"answer": answer}
    
    # 체인 팩토리
    factory = get_chain_factory()
    
    # 응답 생성
    if query_type == "통계":
        chain = factory.create_statistics_response_chain()
        
        try:
            natural_response = await chain.ainvoke({
                "question": question,
                "conditions": conditions,
                "data": data
            })
        except Exception as e:
            print(f"[ERROR] Statistics response failed: {e}")
            natural_response = f"총 {len(data)}건의 통계 결과입니다."
        
        # 통계 포맷 추가
        formatted = _format_statistics(data)
        answer = f"{natural_response}\n\n{formatted}"
    
    else:  # 매물검색
        chain = factory.create_property_response_chain()
        
        try:
            natural_response = await chain.ainvoke({
                "question": question,
                "conditions": conditions,
                "data": data
            })
        except Exception as e:
            print(f"[ERROR] Property response failed: {e}")
            region_str = _get_region_str(conditions)
            natural_response = f"{region_str} 지역에서 총 {len(data)}건이 검색되었습니다."
        
        answer = natural_response
    
    # 검색 조건 요약 추가
    summary = _build_search_summary(conditions)
    if summary:
        answer = f"{summary} 검색 결과입니다.\n\n{answer}"
    
    return {"answer": answer}


def _get_region_str(conditions: Dict[str, Any]) -> str:
    """지역 문자열 생성"""
    region = conditions.get("region", {})
    sido = conditions.get("sido") or region.get("sido") or ""
    sigungu = conditions.get("sigungu") or region.get("sigungu") or ""
    region_name = region.get("name") or ""
    
    # None 문자열 처리
    if sido in [None, "None", "null"]:
        sido = ""
    if sigungu in [None, "None", "null"]:
        sigungu = ""
    
    region_str = f"{sido} {sigungu}".strip()
    
    if not region_str or "None" in region_str:
        region_str = region_name if region_name and "None" not in region_name else "해당"
    
    return region_str


def _build_search_summary(conditions: Dict[str, Any]) -> str:
    """검색 조건 요약"""
    parts = []
    
    # 지역
    region = conditions.get("region", {})
    sido = conditions.get("sido") or region.get("sido") or ""
    sigungu = conditions.get("sigungu") or region.get("sigungu") or ""
    
    if sido and sido != "None":
        parts.append(sido)
    if sigungu and sigungu != "None":
        parts.append(sigungu)
    
    # 가격
    price = conditions.get("price", {})
    if price.get("min"):
        parts.append(f"{price['min']}만원 이상")
    if price.get("max"):
        parts.append(f"{price['max']}만원 이하")
    
    # 주택유형
    if conditions.get("house_type"):
        house_types = conditions["house_type"]
        if isinstance(house_types, list):
            parts.append(", ".join(house_types))
        else:
            parts.append(str(house_types))
    
    # 거래유형
    if conditions.get("deal_type"):
        parts.append(conditions["deal_type"])
    
    return " ".join(parts) if parts else ""


def _format_statistics(data: List[Dict[str, Any]]) -> str:
    """통계 결과 포맷"""
    if not data:
        return "통계 결과가 없습니다."
    
    COLUMN_MAP = {
        "CNT": "건수",
        "COUNT": "건수",
        "SIDO": "시도",
        "SIGUNGU": "시군구",
        "DEAL_TP": "거래유형",
        "AVG_PRICE": "평균가격",
        "TOTAL_PRICE": "총액",
    }
    
    # 단일 행 (단순 집계)
    if len(data) == 1:
        row = data[0]
        
        # 단순 건수
        if len(row) == 1 and any(k in row for k in ["CNT", "COUNT", "총건수"]):
            cnt = row.get("CNT") or row.get("COUNT") or row.get("총건수")
            return f"총 **{int(cnt):,}건**입니다."
        
        # 복합 통계
        parts = []
        for key, value in row.items():
            if value is not None:
                label = COLUMN_MAP.get(key.upper(), key)
                if "PRICE" in key.upper():
                    parts.append(f"- **{label}**: {_format_price(value)}")
                elif "CNT" in key.upper() or "COUNT" in key.upper():
                    parts.append(f"- **{label}**: {int(value):,}건")
                else:
                    parts.append(f"- **{label}**: {value}")
        
        return "\n".join(parts)
    
    # 복수 행
    parts = [f"### 총 {len(data)}개 항목\n"]
    
    for i, row in enumerate(data[:20], 1):
        row_parts = []
        for key, value in row.items():
            if value is not None:
                label = COLUMN_MAP.get(key.upper(), key)
                if "CNT" in key.upper() or "COUNT" in key.upper():
                    row_parts.append(f"{label}: {int(value):,}건")
                else:
                    row_parts.append(f"{label}: {value}")
        
        parts.append(f"**{i}.** " + " | ".join(row_parts))
    
    return "\n".join(parts)


def _format_price(price: Any) -> str:
    """가격 포맷"""
    try:
        price = int(price)
        if price >= 10000:
            억 = price // 10000
            만 = price % 10000
            return f"{억}억 {만}만원" if 만 else f"{억}억"
        return f"{price:,}만원"
    except:
        return str(price)


def format_property_results(data: List[Dict[str, Any]], max_rows: int = 20) -> str:
    """매물 결과 포맷 (API 응답용)"""
    if not data:
        return "검색 조건에 맞는 매물이 없습니다."
    
    count = len(data)
    parts = [f"### 총 {count}건 검색됨\n"]
    
    if count > max_rows:
        parts.append(f"*(상위 {max_rows}건 표시)*\n")
    
    for i, row in enumerate(data[:max_rows], 1):
        parts.append(f"\n**[{i}] {row.get('SLS_TTL', '제목없음')}**")
        
        if row.get("ETC_ADDR"):
            parts.append(f"- 주소: {row['ETC_ADDR']}")
        
        # 가격
        price = row.get("DEAL_PRICE")
        deal_tp = row.get("DEAL_TP")
        if price:
            price_str = _format_price(price)
            deal_type = DEAL_TYPE_MAP.get(str(deal_tp), "")
            parts.append(f"- 가격: {deal_type} {price_str}")
        
        # 면적
        area = row.get("TOT_AREA")
        if area:
            try:
                area_f = float(area)
                pyeong = round(area_f / 3.3, 1)
                parts.append(f"- 면적: {area_f:.1f}m² (약 {pyeong}평)")
            except:
                pass
        
        # 용도
        if row.get("REAL_PURPS"):
            parts.append(f"- 용도: {row['REAL_PURPS']}")
        
        # 사진/링크
        photos = row.get("photos", [])
        if photos:
            parts.append(f"- 사진: {len(photos)}장")
        
        links = row.get("links", [])
        if links:
            parts.append(f"- 링크: {links[0]}")
    
    return "\n".join(parts)
