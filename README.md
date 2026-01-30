# Vacant House RAG Chatbot

부동산 정보 검색 및 정책 문서 조회를 위한 LangGraph 기반 RAG 챗봇

## Overview

빈집 관련 부동산 정보를 자연어로 검색할 수 있는 AI 챗봇입니다. Text-to-SQL로 매물/통계 정보를 조회하고, RAG로 정책 문서와 기본 지식을 검색합니다.

### Features

- Text-to-SQL: 자연어 질문을 Oracle SQL로 변환하여 매물/통계 검색
- RAG 검색: Elasticsearch 하이브리드 검색 (BM25 + 벡터) 으로 정책 문서 조회
- 질의 분류: LLM으로 질문 유형 자동 분류 (매물검색/통계/정책/일반대화)
- 지역 해석: "강남 근처", "역세권" 등 자연어 지역 표현 해석

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      LangGraph Workflow                      │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│   [입력] → [분류] ─┬─ 매물검색/통계 → [조건추출] → [지역해석] │
│                    │                           ↓              │
│                    │               [SQL생성] → [검색]         │
│                    │                           ↓              │
│                    │               [응답생성] → [출력]        │
│                    │                                          │
│                    ├─ 정책고시 → [RAG 정책검색] → [출력]     │
│                    │                                          │
│                    ├─ 기본지식 → [RAG QnA검색] → [출력]      │
│                    │                                          │
│                    └─ 일반대화 → [일반응답] → [출력]         │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

## Project Structure

```
├── api/
│   ├── main.py              # FastAPI 앱
│   └── routes.py            # API 엔드포인트
├── graph/
│   ├── state.py             # 상태 정의 (ChatState, SearchConditions)
│   └── workflow.py          # LangGraph 워크플로우
├── nodes/
│   ├── classifier.py        # 질의 분류 노드
│   ├── extractor.py         # 조건 추출 노드
│   ├── region_resolver.py   # 지역 해석 노드
│   ├── sql_generator.py     # SQL 생성 + 검색 노드
│   ├── rag_search.py        # RAG 검색 노드
│   └── response_generator.py # 응답 생성 노드
├── chains/
│   └── llm_chains.py        # LCEL 체인 팩토리
├── prompts/
│   └── templates.py         # 프롬프트 템플릿
├── services/
│   ├── session.py           # 세션 관리
│   └── history.py           # 채팅 로그/피드백
├── core/
│   ├── database.py          # Oracle 비동기 풀
│   ├── cache.py             # Redis 캐시
│   ├── embedder.py          # Triton 임베딩 (BGE-M3)
│   ├── se_client.py         # Elasticsearch 하이브리드 검색
│   └── minio_client.py      # MinIO 문서 URL
├── config/
│   └── settings.py          # Pydantic Settings
├── requirements.txt
└── CHANGELOG.md
```

## Tech Stack

- LangChain / LangGraph: LLM 오케스트레이션
- vLLM: LLM 서빙 (Qwen, Solar 등)
- Triton Inference Server: BGE-M3 임베딩
- Oracle DB: 매물/통계 데이터
- Elasticsearch: 정책 문서 하이브리드 검색
- MinIO: 문서 파일 저장소
- Redis: 세션/캐시
- FastAPI: REST API

## API Endpoints

```
POST /api/v1/chat
    - 챗봇 대화 (동기)
    
POST /api/v1/chat/stream
    - 챗봇 대화 (스트리밍)
    
GET /api/v1/health
    - 헬스체크
    
POST /api/v1/feedback
    - 응답 피드백 저장
```

## Configuration

환경변수 (.env):

```bash
# LLM
VLLM_URL=http://localhost:8000/v1
VLLM_MODEL=Qwen/Qwen2.5-32B-Instruct

# Embedding
TRITON_URL=localhost:8001
EMBEDDING_MODEL=bge-m3

# Database
ORACLE_HOST=localhost
ORACLE_PORT=1521
ORACLE_SERVICE=ORCL
ORACLE_USER=chatbot
ORACLE_PASSWORD=xxx

# Elasticsearch
ES_URL=http://localhost:9200
ES_INDEX_POLICY=policy_docs
ES_INDEX_QNA=qna_docs

# Redis
REDIS_URL=redis://localhost:6379

# MinIO
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=xxx
MINIO_SECRET_KEY=xxx
```

## Usage

```bash
# 의존성 설치
pip install -r requirements.txt

# 서버 실행
uvicorn api.main:app --host 0.0.0.0 --port 8080

# Docker
docker-compose up -d
```

## Query Examples

```
"서울 강남구에 5억 이하 아파트 있어?"
→ Text-to-SQL로 매물 검색

"용산구 빈집 통계 알려줘"
→ 통계 조회

"빈집 정비사업 지원금 어떻게 신청해?"
→ RAG로 정책 문서 검색

"빈집이 뭐야?"
→ RAG로 기본 지식 검색
```

## Monitoring

- Prometheus: 메트릭 수집
- Grafana: 대시보드
- Langfuse: LLM 트레이싱 (선택)

## License

Private - 선도소프트 내부 프로젝트
