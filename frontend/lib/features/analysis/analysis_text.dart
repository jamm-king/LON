/// 실패 code 별 안내 (B2 실패 화면, P-04).
typedef FailureCopy = ({String title, String reason, String retry});

const _readFailure = (
  title: '대화를 읽지 못했어요',
  reason: '캡처 속 글자가 흐려서\n누가 보낸 메시지인지 구분하기 어려워요.',
  retry: '보낸 사람과 대화 내용이 모두 보이는\n선명한 캡처나 대화 파일을 선택해 주세요.',
);

const _failures = <String, FailureCopy>{
  'UNREADABLE_CAPTURE': _readFailure,
  'INSUFFICIENT_DATA': (
    title: '판독할 대화가 부족해요',
    reason: '두 사람이 주고받은 메시지가\n너무 적어서 점수를 내지 않았어요.',
    retry: '두 사람의 메시지가 4개 이상 들어 있는\n대화 파일이나 캡처를 선택해 주세요.',
  ),
  'GROUP_CHAT_UNSUPPORTED': (
    title: '1:1 대화만 판독할 수 있어요',
    reason: '세 명 이상이 참여한 대화는\n아직 판독하지 않아요.',
    retry: '두 사람만 나눈 대화를\n내보내기 해서 선택해 주세요.',
  ),
  'UNSUPPORTED_FILE': (
    title: '파일을 열지 못했어요',
    reason: '카카오톡 내보내기 파일이나\n대화 캡처가 아닌 것 같아요.',
    retry: '카카오톡 대화방의 대화 내보내기로 받은\n.txt 파일이나 캡처를 선택해 주세요.',
  ),
};

const _fallbackFailure = (
  title: '판독을 끝내지 못했어요',
  reason: '잠시 문제가 있어 판독을 마치지 못했어요.',
  retry: '조금 뒤에 같은 자료로 다시 시도해 주세요.',
);

FailureCopy failureCopy(String? code) => _failures[code] ?? _fallbackFailure;

/// 접수 단계 오류 (POST 응답 code).
String uploadErrorText(String code) => switch (code) {
      'EMPTY_FILE' => '빈 파일이에요. 대화가 들어 있는 파일을 골라 주세요.',
      'FILE_TOO_LARGE' => '파일이 너무 커요. 10MB 이하로 골라 주세요.',
      'UNSUPPORTED_FILE' => '카카오톡 대화 파일이나 캡처만 올릴 수 있어요.',
      'UNAUTHENTICATED' => '로그인이 필요해요. 다시 로그인해 주세요.',
      _ => '접수하지 못했어요. 잠시 뒤 다시 시도해 주세요.',
    };

/// B2 단계 표시: 파일 접수 → 대화 분석 → 결과 정리.
enum ProgressStep { received, analyzing, summarizing }

const progressStepLabels = {
  ProgressStep.received: '파일 접수',
  ProgressStep.analyzing: '대화 분석',
  ProgressStep.summarizing: '결과 정리',
};
