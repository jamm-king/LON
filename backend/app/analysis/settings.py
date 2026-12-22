"""B 판독 설정. 공용 config.py 를 건드리지 않도록 여기서 읽는다."""
import os
import tempfile
from pathlib import Path

MAX_UPLOAD_BYTES = int(os.getenv("ANALYSIS_MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
STORAGE_DIR = Path(os.getenv("ANALYSIS_STORAGE_DIR", str(Path(tempfile.gettempdir()) / "lon-analysis")))
S3_BUCKET = os.getenv("ANALYSIS_S3_BUCKET", "")
S3_PREFIX = os.getenv("ANALYSIS_S3_PREFIX", "analyses/")

AI_PROVIDER = os.getenv("ANALYSIS_AI_PROVIDER", "rule")  # rule | gemini
EMBEDDER = os.getenv("ANALYSIS_EMBEDDER", "hash")  # hash | gemini
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("ANALYSIS_GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_EMBED_MODEL = os.getenv("ANALYSIS_EMBED_MODEL", "gemini-embedding-001")
AI_TIMEOUT_SECONDS = float(os.getenv("ANALYSIS_AI_TIMEOUT_SECONDS", "30"))

LEASE_SECONDS = int(os.getenv("ANALYSIS_LEASE_SECONDS", "120"))
MAX_ATTEMPTS = int(os.getenv("ANALYSIS_MAX_ATTEMPTS", "3"))
WORKER_POLL_SECONDS = float(os.getenv("ANALYSIS_WORKER_POLL_SECONDS", "2"))
CPU_SLOTS = int(os.getenv("ANALYSIS_CPU_SLOTS", "1"))  # 프로세스마다 동시에 도는 파싱 · 임베딩 수
CPU_MODE = os.getenv("ANALYSIS_CPU_MODE", "process")  # process | thread
JOB_SLOTS = int(os.getenv("ANALYSIS_JOB_SLOTS", "2"))  # API 프로세스 하나가 동시에 진행하는 판독 수

MIN_MESSAGES = 4
CHUNK_SIZE = 3
CHUNK_STRIDE = 2
