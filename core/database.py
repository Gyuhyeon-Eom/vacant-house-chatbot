"""Oracle 데이터베이스 클라이언트

비동기 Oracle DB 연결 풀과 쿼리 실행을 담당합니다.
"""
from typing import Optional, List, Dict, Any
import asyncio
from contextlib import asynccontextmanager

# Oracle DB 풀 (런타임에 초기화)
_pool = None


async def init_pool():
    """Oracle 연결 풀 초기화"""
    global _pool
    
    if _pool is not None:
        return _pool
    
    try:
        import oracledb
        from config.settings import get_settings
        
        settings = get_settings()
        oracle = settings.oracle
        
        # Oracle Client 초기화 (Thick 모드)
        if oracle.client_path:
            try:
                oracledb.init_oracle_client(lib_dir=oracle.client_path)
            except Exception:
                pass  # 이미 초기화됨
        
        _pool = oracledb.create_pool_async(
            user=oracle.user,
            password=oracle.password,
            dsn=oracle.dsn,
            min=oracle.pool_min,
            max=oracle.pool_max,
            increment=oracle.pool_increment,
        )
        
        print("[DB] Oracle connection pool initialized")
        return _pool
        
    except Exception as e:
        print(f"[ERROR] Oracle pool init failed: {e}")
        raise


async def get_pool():
    """연결 풀 가져오기"""
    global _pool
    if _pool is None:
        await init_pool()
    return _pool


@asynccontextmanager
async def get_connection():
    """연결 컨텍스트 매니저"""
    pool = await get_pool()
    conn = await pool.acquire()
    try:
        yield conn
    finally:
        await pool.release(conn)


async def execute_query_async(
    sql: str,
    params: Optional[Dict[str, Any]] = None
) -> List[Dict[str, Any]]:
    """
    SQL 쿼리 실행 (비동기)
    
    Args:
        sql: 실행할 SQL
        params: 바인드 파라미터
    
    Returns:
        결과 행 리스트 (딕셔너리)
    """
    async with get_connection() as conn:
        async with conn.cursor() as cursor:
            if params:
                await cursor.execute(sql, params)
            else:
                await cursor.execute(sql)
            
            # 컬럼명 추출
            columns = [col[0] for col in cursor.description] if cursor.description else []
            
            # 결과 페치
            rows = await cursor.fetchall()
            
            # 딕셔너리로 변환
            return [dict(zip(columns, row)) for row in rows]


def execute_query(
    sql: str,
    params: Optional[Dict[str, Any]] = None
) -> List[Dict[str, Any]]:
    """SQL 쿼리 실행 (동기, 호환성용)"""
    import oracledb
    from config.settings import get_settings
    
    settings = get_settings()
    oracle = settings.oracle
    
    try:
        with oracledb.connect(
            user=oracle.user,
            password=oracle.password,
            dsn=oracle.dsn
        ) as conn:
            with conn.cursor() as cursor:
                if params:
                    cursor.execute(sql, params)
                else:
                    cursor.execute(sql)
                
                columns = [col[0] for col in cursor.description] if cursor.description else []
                rows = cursor.fetchall()
                
                return [dict(zip(columns, row)) for row in rows]
                
    except Exception as e:
        print(f"[ERROR] Query execution failed: {e}")
        raise


def check_connection() -> bool:
    """DB 연결 상태 확인"""
    try:
        result = execute_query("SELECT 1 FROM DUAL")
        return len(result) > 0
    except Exception:
        return False


async def close_pool():
    """연결 풀 종료"""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
        print("[DB] Oracle connection pool closed")
