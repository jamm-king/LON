"""D 추천 설정. 공용 config.py 를 건드리지 않도록 여기서 읽는다."""
import os

# demo: 고정 합성 결과 | live: 키가 있는 공급자만 실제 호출하고 나머지는 demo
PROVIDER = os.getenv("DISCOVERY_PROVIDER", "demo")
KAKAO_REST_API_KEY = os.getenv("KAKAO_REST_API_KEY", "")  # 장소: 카카오 로컬 키워드 검색
NAVER_CLIENT_ID = os.getenv("NAVER_CLIENT_ID", "")  # 선물: 네이버 쇼핑 검색
NAVER_CLIENT_SECRET = os.getenv("NAVER_CLIENT_SECRET", "")
MAX_CARDS = 3
