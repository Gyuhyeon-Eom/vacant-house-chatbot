"""LangChain LCEL 체인 정의

PromptTemplate | LLM | OutputParser 패턴으로 체인을 구성합니다.
모든 체인은 비동기로 실행 가능합니다.
"""
from typing import Optional, Any, Dict
from langchain_core.runnables import RunnablePassthrough, RunnableLambda
from langchain_core.output_parsers import JsonOutputParser, StrOutputParser
from langchain_openai import ChatOpenAI

from prompts.templates import (
    CLASSIFICATION_SYSTEM, CLASSIFICATION_TEMPLATE,
    EXTRACTION_SYSTEM, EXTRACTION_TEMPLATE,
    SQL_GENERATION_SYSTEM, SQL_GENERATION_TEMPLATE,
    RESPONSE_SYSTEM, PROPERTY_RESPONSE_TEMPLATE, STATISTICS_RESPONSE_TEMPLATE,
    RAG_SYSTEM, RAG_TEMPLATE,
    GENERAL_CHAT_SYSTEM, GENERAL_CHAT_TEMPLATE,
)


class ChainFactory:
    """
    LCEL 체인 팩토리
    
    LLM 인스턴스를 주입받아 다양한 체인을 생성합니다.
    폐쇄망 환경을 고려해 vLLM 서버를 OpenAI 호환 모드로 사용합니다.
    """
    
    def __init__(
        self,
        base_url: str = "http://localhost:8005/v1",
        model: str = "gpt-oss-20b",
        api_key: str = "EMPTY",
        timeout: float = 60.0
    ):
        self.base_url = base_url
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        
        # LLM 인스턴스 캐시
        self._llm_cache: Dict[str, ChatOpenAI] = {}
    
    def _get_llm(
        self,
        temperature: float = 0.0,
        max_tokens: int = 1024
    ) -> ChatOpenAI:
        """LLM 인스턴스 가져오기 (캐싱)"""
        cache_key = f"{temperature}:{max_tokens}"
        
        if cache_key not in self._llm_cache:
            self._llm_cache[cache_key] = ChatOpenAI(
                model=self.model,
                openai_api_key=self.api_key,
                openai_api_base=self.base_url,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=self.timeout,
            )
        
        return self._llm_cache[cache_key]
    
    # =========================================================================
    # 분류 체인
    # =========================================================================
    
    def create_classification_chain(self):
        """질의 분류 체인 생성"""
        llm = self._get_llm(temperature=0.0, max_tokens=512)
        
        # LCEL 파이프라인: prompt → llm → parser
        chain = (
            {
                "question": lambda x: x.get("question", ""),
                "context": lambda x: x.get("context", ""),
            }
            | CLASSIFICATION_TEMPLATE
            | llm.bind(system=CLASSIFICATION_SYSTEM)
            | JsonOutputParser()
            | RunnableLambda(self._normalize_classification)
        )
        
        return chain
    
    def _normalize_classification(self, result: dict) -> dict:
        """분류 결과 정규화"""
        valid_types = {"매물검색", "정책고시", "기본지식정보", "통계", "일반대화", "ambiguous"}
        
        # types 추출
        if isinstance(result.get("types"), list):
            types = [t for t in result["types"] if t in valid_types]
        elif isinstance(result.get("type"), str):
            types = [result["type"]] if result["type"] in valid_types else []
        else:
            types = []
        
        if not types:
            types = ["매물검색"]  # 기본값
        
        return {
            "types": types[:3],
            "primary": types[0],
            "reason": result.get("reason", "")
        }
    
    # =========================================================================
    # 조건 추출 체인
    # =========================================================================
    
    def create_extraction_chain(self):
        """검색 조건 추출 체인 생성"""
        llm = self._get_llm(temperature=0.0, max_tokens=1024)
        
        chain = (
            {
                "question": lambda x: x.get("question", ""),
                "context": lambda x: x.get("context", ""),
                "previous_conditions": lambda x: str(x.get("previous_conditions", {})),
            }
            | EXTRACTION_TEMPLATE
            | llm.bind(system=EXTRACTION_SYSTEM)
            | JsonOutputParser()
            | RunnableLambda(self._validate_extraction)
        )
        
        return chain
    
    def _validate_extraction(self, result: dict) -> dict:
        """추출 결과 검증 및 기본값 설정"""
        default = {
            "region": {"name": None, "sido": None, "sigungu": None},
            "price": {"min": None, "max": None},
            "house_type": None,
            "deal_type": None,
            "order_by": None,
            "limit": None
        }
        
        if not isinstance(result, dict) or result.get("error"):
            return default
        
        # 기본값 병합
        for key in default:
            if key not in result:
                result[key] = default[key]
        
        # 중첩 객체 검증
        if not isinstance(result.get("region"), dict):
            result["region"] = default["region"]
        if not isinstance(result.get("price"), dict):
            result["price"] = default["price"]
        
        # 전국 검색 처리
        region_name = result.get("region", {}).get("name")
        if region_name in ["전국", "전체", "모든지역"]:
            result["region"] = {"name": None, "sido": None, "sigungu": None}
        
        return result
    
    # =========================================================================
    # SQL 생성 체인
    # =========================================================================
    
    def create_sql_chain(self):
        """SQL 생성 체인"""
        llm = self._get_llm(temperature=0.0, max_tokens=2048)
        
        chain = (
            {
                "question": lambda x: x.get("question", ""),
                "conditions": lambda x: self._format_conditions(x.get("conditions", {})),
                "region_clause": lambda x: x.get("region_clause", ""),
                "few_shot_examples": lambda x: x.get("few_shot_examples", ""),
            }
            | SQL_GENERATION_TEMPLATE
            | llm.bind(system=SQL_GENERATION_SYSTEM)
            | JsonOutputParser()
            | RunnableLambda(self._clean_sql_result)
        )
        
        return chain
    
    def _format_conditions(self, conditions: dict) -> str:
        """조건을 문자열로 포맷"""
        parts = []
        
        region = conditions.get("region", {})
        if region.get("sido"):
            parts.append(f"시도: {region['sido']}")
        if region.get("sigungu"):
            parts.append(f"시군구: {region['sigungu']}")
        
        price = conditions.get("price", {})
        if price.get("min"):
            parts.append(f"최소가격: {price['min']}만원")
        if price.get("max"):
            parts.append(f"최대가격: {price['max']}만원")
        
        if conditions.get("house_type"):
            house_types = conditions["house_type"]
            if isinstance(house_types, list):
                parts.append(f"주택유형: {', '.join(house_types)}")
            else:
                parts.append(f"주택유형: {house_types}")
        
        if conditions.get("deal_type"):
            parts.append(f"거래유형: {conditions['deal_type']}")
        if conditions.get("order_by"):
            parts.append(f"정렬: {conditions['order_by']}")
        if conditions.get("limit"):
            parts.append(f"개수: {conditions['limit']}건")
        
        return ", ".join(parts) if parts else "없음"
    
    def _clean_sql_result(self, result: dict) -> dict:
        """SQL 결과 정리"""
        sql = result.get("sql", "")
        
        if not sql:
            return {"sql": "", "error": "SQL 생성 실패"}
        
        # 정리
        sql = sql.strip().rstrip(";")
        if sql.startswith("```"):
            lines = sql.split("\n")
            sql = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
        
        # 검증
        sql_upper = sql.upper().strip()
        if not sql_upper.startswith("SELECT"):
            return {"sql": sql, "error": "유효하지 않은 SQL"}
        
        dangerous = ["DROP", "DELETE", "UPDATE", "INSERT", "TRUNCATE", "ALTER", "CREATE"]
        for kw in dangerous:
            if kw in sql_upper:
                return {"sql": "", "error": f"위험한 키워드: {kw}"}
        
        return {"sql": sql.strip(), "error": None}
    
    # =========================================================================
    # 응답 생성 체인
    # =========================================================================
    
    def create_property_response_chain(self):
        """매물 검색 응답 생성 체인"""
        llm = self._get_llm(temperature=0.3, max_tokens=512)
        
        chain = (
            {
                "question": lambda x: x["question"],
                "region": lambda x: self._get_region_str(x.get("conditions", {})),
                "price": lambda x: self._get_price_str(x.get("conditions", {})),
                "house_type": lambda x: x.get("conditions", {}).get("house_type") or "",
                "deal_type": lambda x: x.get("conditions", {}).get("deal_type") or "",
                "count": lambda x: len(x.get("data", [])),
            }
            | PROPERTY_RESPONSE_TEMPLATE
            | llm.bind(system=RESPONSE_SYSTEM)
            | JsonOutputParser()
            | RunnableLambda(lambda x: x.get("answer", "검색 결과입니다."))
        )
        
        return chain
    
    def create_statistics_response_chain(self):
        """통계 응답 생성 체인"""
        llm = self._get_llm(temperature=0.3, max_tokens=512)
        
        chain = (
            {
                "question": lambda x: x["question"],
                "region": lambda x: self._get_region_str(x.get("conditions", {})),
                "price": lambda x: self._get_price_str(x.get("conditions", {})),
                "statistics": lambda x: str(x.get("data", [])[:5]),
            }
            | STATISTICS_RESPONSE_TEMPLATE
            | llm.bind(system=RESPONSE_SYSTEM)
            | JsonOutputParser()
            | RunnableLambda(lambda x: x.get("answer", "통계 결과입니다."))
        )
        
        return chain
    
    def _get_region_str(self, conditions: dict) -> str:
        """지역 문자열 생성"""
        region = conditions.get("region", {})
        sido = conditions.get("sido") or region.get("sido") or ""
        sigungu = conditions.get("sigungu") or region.get("sigungu") or ""
        
        if sido in [None, "None", "null"]:
            sido = ""
        if sigungu in [None, "None", "null"]:
            sigungu = ""
        
        region_str = f"{sido} {sigungu}".strip()
        return region_str or "전체 지역"
    
    def _get_price_str(self, conditions: dict) -> str:
        """가격 문자열 생성"""
        price = conditions.get("price", {})
        
        if price.get("min") and price.get("max"):
            return f"{price['min']} ~ {price['max']}만원"
        elif price.get("min"):
            return f"{price['min']}만원 이상"
        elif price.get("max"):
            return f"{price['max']}만원 이하"
        return ""
    
    # =========================================================================
    # RAG 응답 체인
    # =========================================================================
    
    def create_rag_chain(self):
        """RAG 응답 생성 체인"""
        llm = self._get_llm(temperature=0.3, max_tokens=2048)
        
        chain = (
            {
                "question": lambda x: x["question"],
                "context": lambda x: x["context"],
            }
            | RAG_TEMPLATE
            | llm.bind(system=RAG_SYSTEM)
            | StrOutputParser()
            | RunnableLambda(self._trim_to_complete_sentence)
        )
        
        return chain
    
    def _trim_to_complete_sentence(self, text: str) -> str:
        """문장 완성 처리"""
        if not text:
            return text
        
        text = text.strip()
        
        if text.endswith(('.', '?', '!', '다.', '요.')):
            return text
        
        endings = ['다.', '요.', '습니다.', '됩니다.', '있습니다.']
        last_pos = -1
        
        for ending in endings:
            pos = text.rfind(ending)
            if pos > last_pos:
                last_pos = pos + len(ending)
        
        if last_pos > 0:
            return text[:last_pos]
        
        pos = text.rfind('.')
        if pos > 0:
            return text[:pos + 1]
        
        return text
    
    # =========================================================================
    # 일반 대화 체인
    # =========================================================================
    
    def create_general_chat_chain(self):
        """일반 대화 체인"""
        llm = self._get_llm(temperature=0.3, max_tokens=256)
        
        chain = (
            {"question": lambda x: x["question"]}
            | GENERAL_CHAT_TEMPLATE
            | llm.bind(system=GENERAL_CHAT_SYSTEM)
            | JsonOutputParser()
            | RunnableLambda(lambda x: x.get("answer", "무엇을 도와드릴까요?"))
        )
        
        return chain


# 싱글톤 인스턴스 (설정은 런타임에 주입)
_chain_factory: Optional[ChainFactory] = None


def get_chain_factory(
    base_url: str = None,
    model: str = None,
    **kwargs
) -> ChainFactory:
    """ChainFactory 싱글톤 가져오기"""
    global _chain_factory
    
    if _chain_factory is None:
        from config.settings import get_settings
        settings = get_settings()
        
        _chain_factory = ChainFactory(
            base_url=base_url or f"{settings.llm.base_url}/v1",
            model=model or settings.llm.model,
            timeout=settings.llm.timeout,
            **kwargs
        )
    
    return _chain_factory
