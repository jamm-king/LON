import 'counsel_persona.dart';

const demoOpening = '친구와 주말 약속을 잡고 싶어요.';
const demoAnswer = '토요일 오후가 좋아요.';
const demoInterruptedOpening = '친구와 약속 장소를 정하고 싶어요.';
const demoSummaryPrompt = '판독 요약을 다시 보여 주세요.';

// W1B promise_* fixture, docs/analysis.md §6 on dev/b-analysis.
// The W2A demo ID is shared with the local FastAPI session service.
typedef CounselAnalysis = ({String analysisId, String summary});
const CounselAnalysis demoAnalysis = (
  analysisId: '71074d69-e394-4d93-8342-de108d2b5455',
  summary: '상대와 나의 1:1 대화(메시지 4개). 주요 발화: 상대 "이번 주 토요일에 성수에서 볼래?", '
      '상대 "오후 2시에 성수역 3번 출구 어때?".',
);

// The current SSE contract has one reply per turn and no speaker field.
// Only the local two-character demo needs a scripted speaker.
typedef _DemoReply = ({CounselCharacter speaker, List<String> deltas});

_DemoReply? demoReplyFor(String prompt, CounselAnalysis? analysis) {
  if (prompt == demoSummaryPrompt && analysis != null) {
    return (
      speaker: CounselCharacter.not,
      deltas: ['함께 살펴볼까요? ', analysis.summary],
    );
  }
  return _demoTurns[prompt];
}

const _demoTurns = <String, _DemoReply>{
  demoOpening: (
    speaker: CounselCharacter.not,
    deltas: ['어떤 시간대에 ', '만나고 싶으세요?'],
  ),
  demoAnswer: (
    speaker: CounselCharacter.luv,
    deltas: ['토요일 오후에 만나자고 제안하고, ', '친구에게 편한 시간도 물어보세요.'],
  ),
  demoInterruptedOpening: (
    speaker: CounselCharacter.not,
    deltas: ['서로 가기 편한 곳을 ', '먼저 확인해 보세요. 다음으로 '],
  ),
  ...counselExamples,
};

const counselExamples = <String, _DemoReply>{
  '오늘부터 만나기로 했어요.': (
    speaker: CounselCharacter.luv,
    deltas: ['두 분의 시작을 축하해요! ', '오늘 가장 기억에 남는 순간은 언제였어요?'],
  ),
  '기다리던 약속이 취소됐어요.': (
    speaker: CounselCharacter.luv,
    deltas: ['기다린 만큼 속상했겠어요. ', '지금은 아쉬운 마음을 그대로 느껴도 괜찮아요.'],
  ),
  '그 사람한테 보낼 톡을 단톡방에 올렸어요.': (
    speaker: CounselCharacter.not,
    deltas: ['정말 당황했겠어요. ', '잠깐 숨을 고르고, 잘못 보냈다고 짧게 알려도 돼요.'],
  ),
  '친구 사이로 남는 게 좋을까요?': (
    speaker: CounselCharacter.not,
    deltas: ['두 가지를 나눠서 생각해 볼까요? ', '지키고 싶은 것과 달라졌으면 하는 게 각각 뭔가요?'],
  ),
  '내일 단둘이 처음 만나요.': (
    speaker: CounselCharacter.luv,
    deltas: ['첫 만남이라 설레겠어요. ', '같이 해 보고 싶은 일이 있어요?'],
  ),
  '이번엔 제가 먼저 말을 걸어 볼래요.': (
    speaker: CounselCharacter.luv,
    deltas: ['그 용기를 응원해요! ', '두 분이 함께 좋아하는 이야기로 시작해 봐요.'],
  ),
  '몇 년 만에 갑자기 연락이 왔어요.': (
    speaker: CounselCharacter.not,
    deltas: ['뜻밖의 연락에 깜짝 놀랐겠어요. ', '답장은 천천히 생각해도 돼요.'],
  ),
  '답장을 기다리다 밤이 깊었어요.': (
    speaker: CounselCharacter.not,
    deltas: ['오늘은 푹 쉬어요. ', '답장이 왔는지는 내일 아침에 확인해도 괜찮아요.'],
  ),
};
