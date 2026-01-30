"""FastAPI 애플리케이션

메인 애플리케이션 엔트리포인트
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import uvicorn

from config.settings import get_settings
from api.routes import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    애플리케이션 라이프사이클 관리
    
    시작 시 리소스 초기화, 종료 시 정리
    """
    # 시작
    print("[APP] Starting up...")
    
    # DB 풀 초기화
    try:
        from core.database import init_pool
        await init_pool()
    except Exception as e:
        print(f"[WARN] DB pool init failed: {e}")
    
    # Redis 초기화
    try:
        from core.cache import init_redis
        await init_redis()
    except Exception as e:
        print(f"[WARN] Redis init failed: {e}")
    
    # ES 초기화
    try:
        from core.se_client import init_es
        await init_es()
    except Exception as e:
        print(f"[WARN] ES init failed: {e}")
    
    print("[APP] Startup complete")
    
    yield
    
    # 종료
    print("[APP] Shutting down...")
    
    # 리소스 정리
    try:
        from core.database import close_pool
        await close_pool()
    except:
        pass
    
    try:
        from core.cache import close_redis
        await close_redis()
    except:
        pass
    
    try:
        from core.se_client import close_es
        await close_es()
    except:
        pass
    
    try:
        from core.embedder import close_client
        await close_client()
    except:
        pass
    
    print("[APP] Shutdown complete")


def create_app() -> FastAPI:
    """
    애플리케이션 팩토리
    """
    settings = get_settings()
    
    app = FastAPI(
        title="빈집 챗봇 API",
        description="빈집 정보 통합 지원 시스템 챗봇 API (LangGraph 최적화 버전)",
        version="2.0.0",
        lifespan=lifespan
    )
    
    # CORS 설정
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.api.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # 라우터 등록
    app.include_router(router, prefix="/api/v1")
    
    # 루트 경로
    @app.get("/")
    async def root():
        return {
            "name": "빈집 챗봇 API",
            "version": "2.0.0",
            "status": "running",
            "docs": "/docs"
        }
    
    return app


# 앱 인스턴스
app = create_app()


if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(
        "api.main:app",
        host=settings.api.host,
        port=settings.api.port,
        workers=settings.api.workers,
        reload=not settings.is_production
    )
