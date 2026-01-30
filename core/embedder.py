"""임베딩 클라이언트

Triton Inference Server를 사용한 텍스트 임베딩을 담당합니다.
폐쇄망 환경에서 로컬 모델 서버를 사용합니다.
"""
from typing import List, Optional
import httpx
import numpy as np

# 클라이언트 (런타임에 초기화)
_http_client: Optional[httpx.AsyncClient] = None


async def get_client() -> httpx.AsyncClient:
    """HTTP 클라이언트 가져오기"""
    global _http_client
    
    if _http_client is None:
        _http_client = httpx.AsyncClient(timeout=30.0)
    
    return _http_client


async def embed_text_async(text: str) -> List[float]:
    """
    텍스트 임베딩 생성 (비동기)
    
    Triton Inference Server의 BGE-M3 모델을 사용합니다.
    
    Args:
        text: 임베딩할 텍스트
    
    Returns:
        임베딩 벡터 (float 리스트)
    """
    from config.settings import get_settings
    
    settings = get_settings()
    triton = settings.triton
    
    # Triton 요청 구성
    url = f"http://{triton.host}:{triton.http_port}/v2/models/{triton.model}/infer"
    
    # 입력 데이터 구성
    payload = {
        "inputs": [
            {
                "name": "text",
                "shape": [1],
                "datatype": "BYTES",
                "data": [text]
            }
        ],
        "outputs": [
            {"name": "embedding"}
        ]
    }
    
    try:
        client = await get_client()
        response = await client.post(url, json=payload)
        response.raise_for_status()
        
        result = response.json()
        
        # 임베딩 추출
        outputs = result.get("outputs", [])
        for output in outputs:
            if output.get("name") == "embedding":
                data = output.get("data", [])
                if data:
                    return data
        
        raise ValueError("Embedding not found in response")
        
    except httpx.TimeoutException:
        print("[ERROR] Triton embedding timeout")
        raise
    except Exception as e:
        print(f"[ERROR] Embedding failed: {e}")
        raise


async def embed_texts_async(texts: List[str]) -> List[List[float]]:
    """
    배치 텍스트 임베딩 생성
    
    Args:
        texts: 임베딩할 텍스트 리스트
    
    Returns:
        임베딩 벡터 리스트
    """
    from config.settings import get_settings
    
    settings = get_settings()
    triton = settings.triton
    
    url = f"http://{triton.host}:{triton.http_port}/v2/models/{triton.model}/infer"
    
    payload = {
        "inputs": [
            {
                "name": "text",
                "shape": [len(texts)],
                "datatype": "BYTES",
                "data": texts
            }
        ],
        "outputs": [
            {"name": "embedding"}
        ]
    }
    
    try:
        client = await get_client()
        response = await client.post(url, json=payload)
        response.raise_for_status()
        
        result = response.json()
        
        outputs = result.get("outputs", [])
        for output in outputs:
            if output.get("name") == "embedding":
                # 배치 결과를 개별 임베딩으로 분리
                data = output.get("data", [])
                shape = output.get("shape", [])
                
                if len(shape) >= 2:
                    batch_size = shape[0]
                    embedding_dim = shape[1]
                    
                    embeddings = []
                    for i in range(batch_size):
                        start = i * embedding_dim
                        end = start + embedding_dim
                        embeddings.append(data[start:end])
                    
                    return embeddings
        
        raise ValueError("Embeddings not found in response")
        
    except Exception as e:
        print(f"[ERROR] Batch embedding failed: {e}")
        raise


def check_connection() -> bool:
    """Triton 연결 상태 확인"""
    try:
        import httpx
        from config.settings import get_settings
        
        settings = get_settings()
        triton = settings.triton
        
        url = f"http://{triton.host}:{triton.http_port}/v2/health/ready"
        
        with httpx.Client(timeout=5.0) as client:
            response = client.get(url)
            return response.status_code == 200
            
    except Exception:
        return False


async def close_client():
    """HTTP 클라이언트 종료"""
    global _http_client
    if _http_client is not None:
        await _http_client.aclose()
        _http_client = None
