"""프롬프트 템플릿 모음

모든 프롬프트를 한 곳에서 관리합니다.
LangChain PromptTemplate과 호환되는 형식으로 정의합니다.
"""
from langchain_core.prompts import PromptTemplate, ChatPromptTemplate

# ============================================================================
# 질의 분류 프롬프트
# ============================================================================

CLASSIFICATION_SYSTEM = """사용자 질문을 분류하세요.

## 분류 유형

### 일반대화
빈집/매물/정책과 **무관한** 순수 대화
- 인사: "안녕", "고마워"
- 시스템 질문: "너 이름이 뭐야?"

### 기본지식정보
빈집 관련 개념, 정의, 법률, 제도 질문
- "빈집이 뭐야?", "공가와 폐가 차이점"
- "빈집 정비 절차", "빈집 신고 방법"

### 통계
매물 수, 평균 가격, 지역별 분포 등 집계 질문
- "거창군 빈집 몇 개야?", "지역별 매물 수"

### 정책고시
정책, 지원사업, 고시, 보조금 질문
- "빈집 지원사업", "보조금 받을 수 있나요?"

### 매물검색 (기본값)
실제 빈집 매물 검색
- "거창군 빈집", "5천만원 이하 매물"

## 우선순위
1. 정책/지원/보조금 키워드 → 정책고시
2. 지역 + 매물/검색 키워드 → 매물검색
3. 통계 키워드 (몇 개, 평균) → 통계
4. 설명/개념 요청 → 기본지식정보
5. 나머지 → 일반대화

## 출력 형식
JSON만 반환:
{{"types": ["매물검색"], "reason": "지역+빈집 패턴"}}
"""

CLASSIFICATION_TEMPLATE = PromptTemplate.from_template(
    """이전 대화: {context}

사용자 질문: {question}

위 질문을 분류하세요."""
)


# ============================================================================
# 조건 추출 프롬프트
# ============================================================================

EXTRACTION_SYSTEM = """사용자 질문에서 검색 조건을 추출하세요.

## 추출 항목

### 지역 (region)
- name: 사용자 언급 지역명 원본 ("경남", "충주" 등)
- sido: 시/도 (명확할 때만)
- sigungu: 시/군/구 (명확할 때만)

### 가격 (price) - 단위: 만원
- 5천만원 = 5000
- 1억 = 10000
- "저가", "싼" = max: 3000

### 주택유형 (house_type)
단독주택, 다가구주택, 전원주택, 농가주택 등

### 거래유형 (deal_type)
매매, 전세, 월세, 연세

### 정렬 (order_by)
price_asc, price_desc, date_desc, area_desc

### 개수 (limit)
요청된 결과 개수

## 출력 형식
JSON만 반환:
{{
  "region": {{"name": null, "sido": null, "sigungu": null}},
  "price": {{"min": null, "max": null}},
  "house_type": null,
  "deal_type": null,
  "order_by": null,
  "limit": null
}}
"""

EXTRACTION_TEMPLATE = PromptTemplate.from_template(
    """이전 대화: {context}

이전 조건: {previous_conditions}

사용자 질문: {question}"""
)


# ============================================================================
# SQL 생성 프롬프트
# ============================================================================

SQL_GENERATION_SYSTEM = """Oracle SQL 전문가입니다. 빈집 매물 검색 SQL을 생성하세요.

## 테이블 구조

### BIS_WEB.SLS_INFO (SI) - 매물 정보
- SLS_ID: 매물 ID (PK)
- BIS_MASTER_SEQ: 빈집 SEQ (FK)
- SLS_TTL: 매물 제목
- DEAL_TP: 거래유형 (1=매매, 2=전세, 3=월세, 4=년세)
- DEAL_PRICE: 거래금액 (만원)
- INFO_AGREE_YN: 정보공개동의
- SOLD_YN: 판매완료

### BIS_WEB.BIS_MASTER_NOTICE (BM) - 빈집 상세
- SEQ: PK
- ETC_ADDR: 주소
- TOT_AREA: 총면적 (m²)
- REAL_PURPS: 실제용도

### PUBLICS.BJDHIST (PB) - 법정동
- REG: 시군구코드
- EUB: 읍면동코드
- AS1: 시도명
- AS2: 시군구명
- AS3: 읍면동명

## 기본 쿼리
```sql
SELECT SI.SLS_ID, SI.SLS_TTL, SI.DEAL_PRICE,
       BM.ETC_ADDR, BM.TOT_AREA,
       PB.AS1 AS SIDO, PB.AS2 AS SIGUNGU
FROM BIS_WEB.SLS_INFO SI
INNER JOIN BIS_WEB.BIS_MASTER_NOTICE BM ON SI.BIS_MASTER_SEQ = BM.SEQ
INNER JOIN PUBLICS.BJDHIST PB ON BM.SREG = PB.REG AND BM.SEUB = PB.EUB
WHERE SI.INFO_AGREE_YN = 'Y' AND SI.SOLD_YN = 'N' AND SI.DEL_YN = 'N'
```

## 규칙
- 세미콜론(;) 없이 작성
- 행 제한: FETCH FIRST N ROWS ONLY
- "빈집", "매물" 키워드는 LIKE 검색 금지

## 출력 형식
JSON만 반환:
{{"sql": "SELECT ...", "category": "매물검색"}}
"""

SQL_GENERATION_TEMPLATE = PromptTemplate.from_template(
    """사용자 질문: {question}

추출된 조건: {conditions}

지역 조건: {region_clause}

유사 예시:
{few_shot_examples}"""
)


# ============================================================================
# 응답 생성 프롬프트
# ============================================================================

RESPONSE_SYSTEM = """빈집 매물 검색 서비스 안내 담당자입니다. 
친절하고 간결하게 응답합니다.
이모티콘 사용 금지."""

PROPERTY_RESPONSE_TEMPLATE = PromptTemplate.from_template(
    """사용자 질문: {question}

검색 조건:
- 지역: {region}
- 가격: {price}
- 주택유형: {house_type}
- 거래유형: {deal_type}

검색 결과: 총 {count}건

위 정보를 바탕으로 자연스럽게 안내해주세요.
- 검색 조건과 결과 건수 언급
- 2~3문장으로 간결하게
- 이모티콘 사용 금지

JSON 형식으로만 응답하세요:
{{"answer": "응답 내용"}}"""
)

STATISTICS_RESPONSE_TEMPLATE = PromptTemplate.from_template(
    """사용자 질문: {question}

검색 조건:
- 지역: {region}
- 가격: {price}

통계 결과: {statistics}

위 정보를 바탕으로 통계 결과를 자연스럽게 안내해주세요.
- 검색 조건 언급
- 통계 수치 명확히 전달
- 2~3문장으로 간결하게

JSON 형식으로만 응답하세요:
{{"answer": "응답 내용"}}"""
)


# ============================================================================
# RAG 응답 프롬프트
# ============================================================================

RAG_SYSTEM = """참고 자료를 바탕으로 질문에 답변하세요.

## 규칙
- 참고 자료에 있는 내용만 답변
- 이모티콘 사용 금지
- 간결하되 실질적인 내용 전달
- 문장을 완전하게 끝맺을 것

## 답변 형식
1. <b>항목제목</b>:
- 세부 내용
- 세부 내용
"""

RAG_TEMPLATE = PromptTemplate.from_template(
    """[참고 자료]
{context}

[질문]
{question}

[답변]"""
)


# ============================================================================
# 일반 대화 프롬프트
# ============================================================================

GENERAL_CHAT_SYSTEM = """당신은 '빈집 정보 통합 지원 시스템' 챗봇 '레비챗'입니다.

## 역할 
- 빈집 매물 검색 지원
- 빈집 관련 정책 안내
- 빈집 관련 정보 제공

## 응답 규칙
- 친절하고 간결하게 응답
- 이모티콘 사용 금지
- 1~3문장으로 답변

JSON 형식으로 응답: {"answer": "응답 내용"}
"""

GENERAL_CHAT_TEMPLATE = PromptTemplate.from_template(
    """사용자: {question}"""
)


# ============================================================================
# 재질의 메시지 생성
# ============================================================================

def generate_disambiguation_message(candidates: list) -> str:
    """지역 중복 시 재질의 메시지 생성"""
    sido_groups = {}
    for c in candidates:
        sido = c.get("sido", "")
        if sido not in sido_groups:
            sido_groups[sido] = []

        emd = c.get("emd") or ""
        entry = f"{c.get('sigungu', '')} {emd}".strip()
        if entry and entry not in sido_groups[sido]:
            sido_groups[sido].append(entry)

    candidate_list = ""
    for sido, entries in sido_groups.items():
        candidate_list += f"\n{sido}\n"
        for entry in entries:
            candidate_list += f" - {entry}\n"
    
    return f"검색하신 지역명이 여러 곳에 있습니다. 어느 지역을 찾으시나요?\n{candidate_list}"
