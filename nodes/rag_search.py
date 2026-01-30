"""RAG 검색 노드

정책/기본지식 검색을 위한 RAG 노드입니다.
Elasticsearch 하이브리드 검색을 사용합니다.
"""
from typing import Dict, Any, List, Optional
import hashlib
import re
from graph.state import ChatState, Source
from chains.llm_chains import get_chain_factory
from core.cache import cache_get_async, cache_set_async

CACHE_TTL = 86400  # 24시간
INDEX_QNA = "binzib_qna"
INDEX_POLICY = "binzib_policy"


async def search_policy_node(state: ChatState) -> Dict[str, Any]:
    """
    정책 검색 노드
    
    정책/고시 관련 문서를 검색하고 답변을 생성합니다.
    """
    question = state["question"]
    
    return await _search_and_answer(
        question=question,
        index=INDEX_POLICY,
        top_k=5,
        include_title=True
    )


async def search_knowledge_node(state: ChatState) -> Dict[str, Any]:
    """
    기본지식 검색 노드
    
    QnA 문서를 검색하고 답변을 생성합니다.
    """
    question = state["question"]
    
    result = await _search_and_answer(
        question=question,
        index=INDEX_QNA,
        top_k=3,
        include_title=False
    )
    
    # 출처 표시 제거
    if result.get("answer"):
        answer = result["answer"]
        answer = re.sub(r'\s*\(출처\s*(\[\d+\],?\s*)*\)', '', answer)
        answer = re.sub(r'\s*출처\s*:?\s*(\[\d+\],?\s*)*', '', answer)
        answer = re.sub(r'\[\d+\]', '', answer)
        result["answer"] = answer.strip()
        result["sources"] = []  # 기본지식은 소스 숨김
    
    return result


async def _search_and_answer(
    question: str,
    index: str,
    top_k: int = 5,
    include_title: bool = True
) -> Dict[str, Any]:
    """하이브리드 검색 및 답변 생성"""
    
    # 캐시 확인
    cache_key = f"rag:{index}:{hashlib.md5(question.encode()).hexdigest()[:16]}"
    cached = await cache_get_async(cache_key)
    if cached:
        return cached
    
    # 임베딩 생성
    try:
        from core.embedder import embed_text_async
        embedding = await embed_text_async(question)
    except Exception as e:
        print(f"[ERROR] Embedding failed: {e}")
        embedding = None
    
    # 하이브리드 검색
    try:
        from core.se_client import search_hybrid
        hits = await search_hybrid(
            index=index,
            query_text=question,
            query_vector=embedding,
            size=top_k,
            vector_weight=0.6
        )
    except Exception as e:
        print(f"[ERROR] Search failed: {e}")
        return {
            "answer": "관련 정보를 찾을 수 없습니다. 다른 키워드로 검색해 주세요.",
            "sources": [],
            "error": str(e)
        }
    
    if not hits:
        return {
            "answer": "관련 정보를 찾을 수 없습니다. 다른 키워드로 검색해 주세요.\n예: '빈집 정비 절차'",
            "sources": []
        }
    
    # 컨텍스트 및 소스 구성
    context_parts = []
    sources: List[Source] = []
    
    for i, hit in enumerate(hits, 1):
        src = hit.get("_source", {})
        text = src.get("answer", src.get("content", src.get("text", "")))
        title = src.get("question", src.get("title", f"문서{i}"))
        score = hit.get("_score", 0)
        minio_path = src.get("source_file", "")
        
        # presigned URL 생성
        presigned_url = ""
        if minio_path:
            try:
                from core.minio_client import get_presigned_url
                presigned_url = get_presigned_url(minio_path)
            except:
                pass
        
        # 컨텍스트 추가
        if include_title:
            context_parts.append(f"[{i}] {title}\n{text}")
        else:
            context_parts.append(f"[{i}] {text}")
        
        # 소스 추가
        sources.append({
            "filename": src.get("filename", ""),
            "page": src.get("page"),
            "title": title,
            "score": round(score, 3),
            "text": text[:500],
            "full_text": text,
            "minio_path": minio_path,
            "minio_url": presigned_url,
            "doc_id": src.get("doc_id", "")
        })
    
    context = "\n\n".join(context_parts)
    
    # RAG 응답 생성
    factory = get_chain_factory()
    chain = factory.create_rag_chain()
    
    try:
        answer = await chain.ainvoke({
            "question": question,
            "context": context
        })
    except Exception as e:
        print(f"[ERROR] RAG response generation failed: {e}")
        return {
            "answer": "관련 정책 정보를 찾을 수 없습니다.",
            "sources": [],
            "error": str(e)
        }
    
    # 참고문서 추가 (정책 검색 시)
    if include_title and sources:
        answer = _append_source_links(answer, sources)
    
    # 중복 소스 제거
    seen = set()
    unique_sources = []
    for s in sources:
        key = s.get("filename") or s.get("title") or s.get("minio_url")
        if key and key not in seen:
            seen.add(key)
            unique_sources.append(s)
    
    result = {
        "answer": answer,
        "sources": unique_sources
    }
    
    # 캐시 저장
    await cache_set_async(cache_key, result, ttl=CACHE_TTL)
    
    return result


def _append_source_links(answer: str, sources: List[Source]) -> str:
    """참고문서 링크 추가"""
    if not sources:
        return answer
    
    answer += "\n\n[참고문서]\n"
    seen_files = set()
    idx = 0
    
    # 최대 점수 계산
    max_score = sources[0].get("score", 1) if sources else 1
    
    for s in sources:
        if idx >= 3:
            break
        
        filename = s.get("filename") or s.get("title", "")
        
        # 중복 제외
        if filename in seen_files:
            continue
        
        # 제외 키워드
        exclude_keywords = ['LLM학습', '의견검토.xlsx']
        if any(kw in filename for kw in exclude_keywords):
            continue
        
        seen_files.add(filename)
        
        title = s.get("title", "문서")
        if "/" in title:
            title = title.split("/")[-1]
        
        minio_url = s.get("minio_url", "")
        page_info = f" | {s.get('page')}페이지" if s.get("page") else ""
        
        score = s.get("score", 0)
        score_pct = int((score / max_score) * 100) if max_score > 0 else 85
        
        if minio_url:
            answer += f"▶ {title}{page_info}  (관련도 {score_pct}%)\n"
            answer += f'    └ <a href="{minio_url}" style="color: #2563eb; text-decoration: underline;">다운로드</a>\n\n'
        else:
            answer += f"▶ {title}{page_info}  (관련도 {score_pct}%)\n\n"
        
        idx += 1
    
    return answer


async def general_chat_node(state: ChatState) -> Dict[str, Any]:
    """
    일반 대화 노드
    
    인사, 시스템 질문 등 일반적인 대화를 처리합니다.
    """
    question = state["question"]
    
    factory = get_chain_factory()
    chain = factory.create_general_chat_chain()
    
    try:
        answer = await chain.ainvoke({"question": question})
    except Exception as e:
        print(f"[ERROR] General chat failed: {e}")
        answer = "안녕하세요! 빈집 정보 통합 지원 챗봇 레비챗입니다. 무엇을 도와드릴까요?"
    
    return {"answer": answer}
