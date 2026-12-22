// T11 · NF-11 판독 화면 큰 글자 검수 (flutter test test/analysis/analysis_large_text_test.dart).
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:lon_app/features/analysis/analysis_client.dart';
import 'package:lon_app/features/analysis/analysis_screen.dart';

const phones = {'작은 폰 360x640': Size(360, 640), '큰 폰 412x915': Size(412, 915)};

Future<void> openB1(WidgetTester tester, Size size, double scale) async {
  tester.view
    ..physicalSize = size * 3
    ..devicePixelRatio = 3;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(MaterialApp(
    builder: (context, child) => MediaQuery(
      data:
          MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(scale)),
      child: child!,
    ),
    home: AnalysisScreen(
      client: AnalysisClient(
        backend: DemoAnalysisBackend(pollsUntilDone: 1),
        latency: Duration.zero,
      ),
      onStartCounsel: (context, id) {},
    ),
  ));
  await tester.pumpAndSettle();
}

Future<void> tapText(WidgetTester tester, String text) async {
  final target = find.text(text).last;
  await tester.ensureVisible(target);
  await tester.pumpAndSettle();
  await tester.tap(target);
  await tester.pumpAndSettle();
}

Future<void> runToEnd(WidgetTester tester, String kind, String sample,
    {required bool image}) async {
  if (kind != '호감도') await tapText(tester, kind);
  await tapText(tester, image ? '캡처 선택' : '파일 선택');
  await tapText(tester, sample);
  await tapText(tester, '판독 시작하기');
  for (var i = 0; i < 4; i++) {
    await tester.pump(const Duration(seconds: 1));
  }
  await tester.pumpAndSettle();
}

Future<void> scrollThrough(WidgetTester tester) async {
  final scrollable = find.byType(Scrollable).first;
  for (var i = 0; i < 8; i++) {
    await tester.drag(scrollable, const Offset(0, -300));
    await tester.pumpAndSettle();
  }
}

void main() {
  for (final MapEntry(key: phone, value: size) in phones.entries) {
    for (final scale in [1.0, 1.5]) {
      final name = '$phone 글자 ${(scale * 100).round()}%';

      testWidgets('$name B1 선택 화면이 잘리지 않고 버튼에 이름이 있다', (tester) async {
        await openB1(tester, size, scale);
        await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
        await scrollThrough(tester);
        expect(find.text('판독 시작하기'), findsOneWidget);
      });

      testWidgets('$name 호감도 B2 → B3 결과', (tester) async {
        await openB1(tester, size, scale);
        await runToEnd(tester, '호감도', '성수 약속.txt', image: false);
        expect(find.text('판독 결과'), findsOneWidget);
        expect(find.text('AI 추정'), findsOneWidget);
        await scrollThrough(tester);
        expect(find.text('이 내용으로 상담하기'), findsOneWidget);
      });

      testWidgets('$name 다툼 B3 결과와 삭제 확인 창', (tester) async {
        await openB1(tester, size, scale);
        await runToEnd(tester, '다툼', '주말 다툼.txt', image: false);
        expect(find.text('다툼의 책임 비율'), findsOneWidget);
        await scrollThrough(tester);
        final delete = find.bySemanticsLabel(RegExp('삭제'));
        expect(delete, findsWidgets);
        await tester.tap(delete.first);
        await tester.pumpAndSettle();
        expect(find.text('판독 자료를 삭제할까요?'), findsOneWidget);
        expect(find.text('자료 삭제하기'), findsOneWidget);
        await tapText(tester, '취소');
      });

      testWidgets('$name 읽지 못한 캡처는 실패 안내와 다시 고르기', (tester) async {
        await openB1(tester, size, scale);
        await runToEnd(tester, '호감도', '흐린 캡처.png', image: true);
        expect(find.text('판독 실패'), findsOneWidget);
        await scrollThrough(tester);
        expect(find.text('다른 자료 선택하기'), findsOneWidget);
      });
    }
  }
}
