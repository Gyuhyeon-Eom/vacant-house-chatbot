"""MinIO 클라이언트

문서 다운로드 URL 생성을 담당합니다.
"""
from typing import Optional
from datetime import timedelta
from minio import Minio

# MinIO 클라이언트 (런타임에 초기화)
_minio_client: Optional[Minio] = None


def get_minio_client() -> Minio:
    """MinIO 클라이언트 가져오기"""
    global _minio_client
    
    if _minio_client is None:
        from config.settings import get_settings
        
        settings = get_settings()
        minio = settings.minio
        
        _minio_client = Minio(
            minio.host,
            access_key=minio.access_key,
            secret_key=minio.secret_key,
            secure=False
        )
    
    return _minio_client


def get_presigned_url(
    minio_path: str,
    expires_hours: int = 1
) -> str:
    """
    Presigned URL 생성
    
    Args:
        minio_path: MinIO 경로 (bucket/object)
        expires_hours: 만료 시간 (시간)
    
    Returns:
        다운로드 URL
    """
    if not minio_path:
        return ""
    
    try:
        client = get_minio_client()
        
        # 경로 파싱
        parts = minio_path.split("/", 1)
        if len(parts) < 2:
            return ""
        
        bucket = parts[0]
        object_name = parts[1]
        
        # Presigned URL 생성
        url = client.presigned_get_object(
            bucket_name=bucket,
            object_name=object_name,
            expires=timedelta(hours=expires_hours)
        )
        
        # 외부 접근용 URL로 변환 (필요시)
        from config.settings import get_settings
        settings = get_settings()
        
        if settings.minio.external_host:
            url = url.replace(
                settings.minio.host,
                settings.minio.external_host
            )
        
        return url
        
    except Exception as e:
        print(f"[ERROR] Presigned URL generation failed: {e}")
        return ""


def upload_file(
    file_path: str,
    bucket: str,
    object_name: str
) -> bool:
    """
    파일 업로드
    
    Args:
        file_path: 로컬 파일 경로
        bucket: 버킷명
        object_name: 객체명
    
    Returns:
        성공 여부
    """
    try:
        client = get_minio_client()
        
        # 버킷 확인/생성
        if not client.bucket_exists(bucket):
            client.make_bucket(bucket)
        
        # 업로드
        client.fput_object(bucket, object_name, file_path)
        return True
        
    except Exception as e:
        print(f"[ERROR] File upload failed: {e}")
        return False


def download_file(
    bucket: str,
    object_name: str,
    file_path: str
) -> bool:
    """
    파일 다운로드
    
    Args:
        bucket: 버킷명
        object_name: 객체명
        file_path: 저장할 로컬 경로
    
    Returns:
        성공 여부
    """
    try:
        client = get_minio_client()
        client.fget_object(bucket, object_name, file_path)
        return True
        
    except Exception as e:
        print(f"[ERROR] File download failed: {e}")
        return False
