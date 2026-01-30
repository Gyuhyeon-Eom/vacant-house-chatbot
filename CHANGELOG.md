# CHANGELOG

빈집 챗봇 최적화 변경 이력

## [2.0.0] - 2025-01-31

### 🏗️ 아키텍처 변경

#### LangGraph StateGraph 도입
- **워크플로우 재설계**: 기존 순차 처리 → StateGraph 기반 워크플로우
- **노드 기반 처리**: 분류 → 조건추출 → 지역해석 → SQL생성 → 검색 → 응답생성
- **조건부 엣지**: query_type에 따른 자동 분기 (매물검색/정책/기본지식/일반대화)
- **상태 관리**: TypedDict 기반 타입 안전한 상태 정의 (`ChatState`)

#### LangChain LCEL 체인 적용
- **체인 패턴**: `PromptTemplate | LLM | OutputParser` 패턴 일관 적용
- **ChainFactory**: 체인 생성 팩토리로 LLM 인스턴스 캐싱
- **비동기 실행**: 모든 체인 `ainvoke()` 지원

### 📁 코드 구조 변경

#### 모듈 분리 (chat.py 600줄 → 10개 모듈)
```
챗봇[최적화]/
├── graph/
│   ├── state.py        # 상태 정의 (ChatState, SearchConditions)
│   └── workflow.py     # LangGraph 워크플로우 정의
├── nodes/
│   ├── classifier.py       # 분류 노드
│   ├── extractor.py        # 조건 추출 노드
│   ├── region_resolver.py  # 지역 해석 노드
│   ├── sql_generator.py    # SQL 생성 + 검색 노드
│   ├── rag_search.py       # RAG 검색 노드 (정책/기본지식)
│   └── response_generator.py # 응답 생성 노드
├── chains/
│   └── llm_chains.py   # LCEL 체인 팩토리
├── prompts/
│   └── templates.py    # 프롬프트 템플릿 통합
├── services/
│   ├── session.py      # 세션 관리
│   └── history.py      # 채팅 로그/피드백
├── core/
│   ├── database.py     # Oracle 비동기 풀
│   ├── cache.py        # Redis 캐시
│   ├── embedder.py     # Triton 임베딩
│   ├── se_client.py    # Elasticsearch 하이브리드 검색
│   └── minio_client.py # MinIO 문서 URL
├── config/
│   └── settings.py     # Pydantic Settings
└── api/
    ├── main.py         # FastAPI 앱
    └── routes.py       # API 엔드포인트
```

### 🔧 개선사항

#### 중복 코드 제거
- `generate_natural_response`, `generate_natural_response_stream` → `PropertyResponseChain`, `StatisticsResponseChain`으로 통합
- 지역 문자열 생성 로직 → `_get_region_str()` 유틸리티로 통합
- 캐시 키 생성 → 각 노드에서 일관된 패턴 사용

#### 에러 핸들링 통일
- 모든 노드에서 try-except + fallback 패턴
- 체인 실행 실패 시 기본값 반환
- DB/외부 서비스 연결 실패 시 graceful degradation

#### 폐쇄망 환경 고려
- 외부 API 의존성 없음 (vLLM, Triton 로컬 서버 사용)
- 오프라인 프롬프트 템플릿
- 환경 변수 기반 설정 (.env 호환)

### 📊 성능 개선

- **LLM 캐싱**: temperature/max_tokens별 LLM 인스턴스 재사용
- **비동기 처리**: 모든 I/O 작업 async/await
- **연결 풀링**: Oracle, Redis, ES 연결 풀 관리
- **배치 처리**: 사진/링크 조회 시 병렬 실행

### 🔄 마이그레이션 가이드

#### 기존 코드와의 호환성
- 기존 `.env` 파일 그대로 사용 가능
- 기존 `docker-compose` 파일 그대로 사용 가능
- API 엔드포인트 동일 (`/api/v1/chat`, `/api/v1/health` 등)

#### 주요 import 변경
```python
# 기존
from services.chat import process_query

# 변경
from graph.workflow import process_query_with_session
```

### 📋 TODO

- [ ] 스트리밍 응답 LangGraph 네이티브 지원
- [ ] Langfuse 트레이싱 통합
- [ ] 테스트 코드 작성
- [ ] 파이프라인 최적화 (Step 병렬화)

---

## [1.0.0] - 기존 버전

원본 코드 (빈집[최종코드]/챗봇/)
