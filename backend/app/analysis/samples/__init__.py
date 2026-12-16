"""W1B 합성 자료. 같은 4개 발화를 텍스트 3형식과 캡처 1장으로 둔다."""
import hashlib
from pathlib import Path

from ..schemas import CaptureMessage, CaptureReading

DIR = Path(__file__).parent

PROMISE_PARTNER = "민준"
PROMISE_UTTERANCES = (
    ("민준", "이번 주 토요일에 성수에서 볼래?"),
    ("서연", "좋아! 몇 시쯤?"),
    ("민준", "오후 2시에 성수역 3번 출구 어때?"),
    ("서연", "응 그때 봐 ㅎㅎ"),
)
PROMISE_SEARCH_QUERY = "몇 시에 어디서 만나기로 했어?"
PROMISE_SEARCH_SENTENCE = "오후 2시에 성수역 3번 출구 어때?"
PROMISE_FILES = ("promise_pc.txt", "promise_android.txt", "promise_ios.txt")
PROMISE_CAPTURE = "promise_capture.png"
DISPUTE_FILE = "dispute_pc.txt"


def read_sample(name: str) -> bytes:
    """합성 파일 바이트."""
    return (DIR / name).read_bytes()


def _promise_reading() -> CaptureReading:
    return CaptureReading(
        readable=True,
        partner_name=PROMISE_PARTNER,
        messages=[
            CaptureMessage(
                side="other" if speaker == PROMISE_PARTNER else "me",
                speaker=speaker if speaker == PROMISE_PARTNER else None,
                text=text,
            )
            for speaker, text in PROMISE_UTTERANCES
        ],
    )


def known_captures() -> dict[str, CaptureReading]:
    """합성 캡처 해시 → 정답 판독."""
    digest = hashlib.sha256(read_sample(PROMISE_CAPTURE)).hexdigest()
    return {digest: _promise_reading()}
