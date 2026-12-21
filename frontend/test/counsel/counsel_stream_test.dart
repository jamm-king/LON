import 'dart:convert';

import '../../lib/features/counsel/counsel_client.dart';
import '../../lib/features/counsel/counsel_persona.dart';

const firstDelta = 'event: delta\ndata: {"turn_id":"a1","text":"어떤 시간대에 "}\n\n';
const secondDelta =
    'event: delta\ndata: {"turn_id":"a1","text":"만나고 싶으세요?"}\n\n';
const done = 'event: done\ndata: {"turn_id":"a1","hints":[]}\n\n';
const partial =
    (text: '어떤 시간대에 ', hints: noHints, status: CounselTurnStatus.streaming);
const fullText = '어떤 시간대에 만나고 싶으세요?';

void expectUpdates(
  String name,
  List<CounselTurnUpdate> actual,
  List<CounselTurnUpdate> expected,
) {
  if (actual.length != expected.length ||
      Iterable<int>.generate(expected.length)
          .any((i) => actual[i] != expected[i])) {
    throw StateError('$name\n기대: $expected\n실제: $actual');
  }
  print('PASS $name');
}

Future<List<CounselTurnUpdate>> readBytes(String sse) {
  // One byte per chunk splits both framing and UTF-8 code points.
  final chunks = utf8.encode(sse).map((byte) => [byte]);
  return readCounselTurn(Stream.fromIterable(chunks), turnId: 'a1').toList();
}

Stream<List<int>> brokenConnection() async* {
  yield utf8.encode(firstDelta);
  throw StateError('합성 연결 종료');
}

Future<void> main() async {
  expectUpdates(
    '프레임과 한글 바이트가 분리돼도 delta를 순서대로 합치고 done에서 확정',
    await readBytes('$firstDelta$secondDelta$done'.replaceAll('\n', '\r\n')),
    [
      partial,
      (text: fullText, hints: noHints, status: CounselTurnStatus.streaming),
      (text: fullText, hints: noHints, status: CounselTurnStatus.complete),
    ],
  );

  const incomplete = [
    partial,
    (text: '어떤 시간대에 ', hints: noHints, status: CounselTurnStatus.incomplete),
  ];
  expectUpdates('done 없는 EOF', await readBytes(firstDelta), incomplete);
  expectUpdates(
    '빈 줄이 오기 전에 끊긴 done',
    await readBytes('$firstDelta${done.substring(0, done.length - 1)}'),
    incomplete,
  );
  expectUpdates(
    'error 뒤에 done이 와도 미완료 유지',
    await readBytes('${firstDelta}event: error\ndata: {}\n\n$done'),
    incomplete,
  );
  expectUpdates(
    '다른 턴의 delta와 done 무시',
    await readBytes(firstDelta + '$secondDelta$done'.replaceAll('a1', 'a2')),
    incomplete,
  );
  expectUpdates(
    '전송 오류에서 받은 텍스트 유지',
    await readCounselTurn(brokenConnection(), turnId: 'a1').toList(),
    incomplete,
  );

  const client = CounselClient();
  final sessionIds = <String>{};
  final uuid4 = RegExp(
    r'^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$',
  );
  for (final persona in CounselPersona.values) {
    final session = await client.createSession(persona);
    if (session.persona != persona ||
        !uuid4.hasMatch(session.id) ||
        !sessionIds.add(session.id)) {
      throw StateError('선택한 상담사로 고유한 세션을 생성하지 못했습니다.');
    }
  }
  print('PASS 각 상담사 선택에서 고유한 로컬 세션 생성');

  final session = await client.createSession(CounselPersona.luvAndNot);
  expectUpdates(
    '합성 첫 입력에서 추가 질문 확정',
    await client
        .sendTurn(session: session, text: demoOpening, turnId: 'a1')
        .toList(),
    [
      partial,
      (text: fullText, hints: noHints, status: CounselTurnStatus.streaming),
      (text: fullText, hints: noHints, status: CounselTurnStatus.complete),
    ],
  );
  expectUpdates(
    '합성 답변에서 조언 확정',
    await client
        .sendTurn(session: session, text: demoAnswer, turnId: 'a2')
        .toList(),
    const [
      (
        text: '토요일 오후에 만나자고 제안하고, ',
        hints: noHints,
        status: CounselTurnStatus.streaming
      ),
      (
        text: '토요일 오후에 만나자고 제안하고, 친구에게 편한 시간도 물어보세요.',
        hints: noHints,
        status: CounselTurnStatus.streaming,
      ),
      (
        text: '토요일 오후에 만나자고 제안하고, 친구에게 편한 시간도 물어보세요.',
        hints: noHints,
        status: CounselTurnStatus.complete,
      ),
    ],
  );
  expectUpdates(
    '합성 중단 시연에서 받은 텍스트 미완료 표시',
    await client
        .sendTurn(session: session, text: demoInterruptedOpening, turnId: 'a3')
        .toList(),
    const [
      (
        text: '서로 가기 편한 곳을 ',
        hints: noHints,
        status: CounselTurnStatus.streaming
      ),
      (
        text: '서로 가기 편한 곳을 먼저 확인해 보세요. 다음으로 ',
        hints: noHints,
        status: CounselTurnStatus.streaming,
      ),
      (
        text: '서로 가기 편한 곳을 먼저 확인해 보세요. 다음으로 ',
        hints: noHints,
        status: CounselTurnStatus.incomplete,
      ),
    ],
  );
}
