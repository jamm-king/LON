// 실행: frontend 폴더에서 dart run test/analysis/analysis_client_test.dart
import '../../lib/features/analysis/analysis_client.dart';
import '../../lib/features/analysis/analysis_models.dart';
import '../../lib/features/analysis/analysis_text.dart';

void check(String name, bool ok, [Object? actual]) {
  if (!ok) throw StateError('$name\n실제: $actual');
  print('PASS $name');
}

Future<Object?> caught(Future<Object?> future) async {
  try {
    return await future;
  } on Object catch (error) {
    return error;
  }
}

Object? caughtSync(Object? Function() run) {
  try {
    return run();
  } on Object catch (error) {
    return error;
  }
}

AnalysisFile sample(String key) =>
    analysisSampleFiles.firstWhere((f) => f.sampleKey == key);

Future<void> main() async {
  final client = AnalysisClient(
    backend: DemoAnalysisBackend(pollsUntilDone: 2),
    latency: Duration.zero,
  );

  // 접수 → queued → processing → ready (B2 단계 표시 순서)
  final ticket =
      await client.submit(AnalysisKind.interest, sample('promise_pc.txt'));
  check('접수 응답은 queued', ticket.status == AnalysisStatus.queued, ticket);
  check('ID 는 UUID 모양', RegExp(r'^[0-9a-f-]{36}$').hasMatch(ticket.id),
      ticket.id);
  check('성수 약속 텍스트는 상담 예시 ID', ticket.id == promiseDemoAnalysisId, ticket.id);
  final polls = [
    for (var i = 0; i < 3; i++) (await client.fetch(ticket.id)).status.name
  ];
  check(
    '조회는 queued → processing → ready',
    polls.join(',') == 'queued,processing,ready',
    polls,
  );

  final ready = await client.fetch(ticket.id);
  final report = ready.report!;
  check('호감도 점수는 서버 규칙 모델과 같은 75', report.score == 75, report.score);
  check('호감도에는 비율이 없다', report.shares == null);
  check('단서 3개', report.clues.length == 3, report.clues.length);
  check('장소 추천 키워드', ready.hints.single == (kind: 'place', keyword: '성수동 디저트'),
      ready.hints);

  final quick = AnalysisClient(
    backend: DemoAnalysisBackend(pollsUntilDone: 0),
    latency: Duration.zero,
  );
  final dispute = await quick.fetch(
    (await quick.submit(AnalysisKind.dispute, sample('dispute_pc.txt'))).id,
  );
  final shares = dispute.report!.shares!;
  check('다툼 비율 57:43', shares[0] == 57 && shares[1] == 43, shares);
  check('다툼 비율 합 100', shares[0] + shares[1] == 100);
  check('다툼 단서는 화자 순서',
      dispute.report!.clues.map((c) => c.speaker).join(',') == '0,1');
  check('선물 추천 키워드', dispute.hints.single.kind == 'gift');

  final capture = await quick.fetch(
    (await quick.submit(AnalysisKind.interest, sample('promise_capture.png')))
        .id,
  );
  check('캡처는 보낸 시각이 없어 71', capture.report!.score == 71, capture.report!.score);

  final blurry = await quick.fetch(
    (await quick.submit(AnalysisKind.interest, sample('blurry.png'))).id,
  );
  check('흐린 캡처는 실패',
      blurry.status == AnalysisStatus.failed && blurry.report == null);
  check('실패 code', blurry.code == 'UNREADABLE_CAPTURE', blurry.code);
  check('실패 안내 제목', failureCopy(blurry.code).title == '대화를 읽지 못했어요');
  check('모르는 code 는 기본 안내', failureCopy('X').title == '판독을 끝내지 못했어요');
  check('접수 오류 문구', uploadErrorText('EMPTY_FILE').startsWith('빈 파일'));

  final unknown = await caught(
    quick.submit(
      AnalysisKind.interest,
      const AnalysisFile(
          name: 'x', description: '', isImage: false, sampleKey: 'nope'),
    ),
  );
  check(
    '모르는 자료는 UNSUPPORTED_FILE',
    unknown is AnalysisUploadError && unknown.code == 'UNSUPPORTED_FILE',
    unknown,
  );

  // 삭제 후에는 조회 · 재삭제 모두 404
  await client.delete(ticket.id);
  check(
      '삭제 후 조회는 없음', await caught(client.fetch(ticket.id)) is AnalysisNotFound);
  check(
      '두 번 삭제도 없음', await caught(client.delete(ticket.id)) is AnalysisNotFound);

  // 계약 파싱 (T03: 비율 합이 100 이 아니면 확정하지 않는다)
  final bad = caughtSync(
    () => AnalysisView.fromJson({
      'id': 'b1',
      'status': 'ready',
      'report': {
        'kind': 'dispute',
        'explanation': 'e',
        'shares': [60, 60],
      },
    }),
  );
  check('합이 100 이 아닌 비율은 거부', bad is FormatException, bad);
  final noScore = caughtSync(
    () => AnalysisReport.fromJson({'kind': 'interest', 'explanation': 'e'}),
  );
  check('점수 없는 호감도는 거부', noScore is FormatException, noScore);
  final over = caughtSync(
    () => AnalysisReport.fromJson(
        {'kind': 'interest', 'explanation': 'e', 'score': 101}),
  );
  check('100 초과 점수는 거부', over is FormatException, over);
  final contract = AnalysisView.fromJson({
    'id': 'b1',
    'status': 'ready',
    'report': {
      'kind': 'dispute',
      'explanation': '약속 시간을 서로 다르게 이해했다.',
      'shares': [45, 55],
    },
    'hints': [
      {'kind': 'gift', 'keyword': '화해 꽃다발'},
    ],
  });
  check('계약 문서 예시를 읽는다',
      contract.report!.shares![1] == 55 && contract.report!.clues.isEmpty);
  final queued = AnalysisView.fromJson({'id': 'b1', 'status': 'queued'});
  check('진행 중에는 결과가 없다', queued.report == null && queued.hints.isEmpty);
  final status = caughtSync(
      () => AnalysisView.fromJson({'id': 'b1', 'status': 'deleting'}));
  check('deleting 은 앱 상태가 아니다', status is FormatException, status);
  check('유형 이름', AnalysisKind.fromWire('dispute') == AnalysisKind.dispute);
  check(
      '합성 자료 4개 (텍스트 2 · 캡처 2)',
      analysisSampleFiles.where((f) => f.isImage).length == 2 &&
          analysisSampleFiles.length == 4);
}
