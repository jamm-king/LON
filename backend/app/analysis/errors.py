"""판독 도메인 예외. 라우터가 code 와 상태 번호로 바꾼다."""


class AnalysisError(Exception):
    status_code = 500
    code = "INTERNAL_ERROR"


class AnalysisNotFound(AnalysisError):
    status_code = 404
    code = "ANALYSIS_NOT_FOUND"


class AnalysisNotReady(AnalysisError):
    status_code = 409
    code = "ANALYSIS_NOT_READY"


class UnsupportedFile(AnalysisError):
    status_code = 415
    code = "UNSUPPORTED_FILE"


class EmptyFile(AnalysisError):
    status_code = 422
    code = "EMPTY_FILE"


class FileTooLarge(AnalysisError):
    status_code = 422
    code = "FILE_TOO_LARGE"


class StorageUnavailable(AnalysisError):
    status_code = 503
    code = "STORAGE_UNAVAILABLE"


class AiUnavailable(AnalysisError):
    """AI 일시 장애. 작업자는 재시도한다."""

    status_code = 503
    code = "AI_UNAVAILABLE"


class AnalysisFailure(Exception):
    """재시도해도 같은 결과. 작업을 failed 로 끝낸다."""

    code = "ANALYSIS_FAILED"


class InsufficientData(AnalysisFailure):
    code = "INSUFFICIENT_DATA"


class UnreadableCapture(AnalysisFailure):
    code = "UNREADABLE_CAPTURE"


class GroupChatUnsupported(AnalysisFailure):
    code = "GROUP_CHAT_UNSUPPORTED"
