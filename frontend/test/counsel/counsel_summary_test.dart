import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:lon_app/features/counsel/counsel_demo.dart' show demoAnalysis;
import 'package:lon_app/features/counsel/counsel_persona.dart';
import 'package:lon_app/features/counsel/counsel_screen.dart';

const _prompt = '판독 요약을 다시 보여 주세요.';
const _unlinked = '연결된 판독 요약 없음';
const _linked = '판독 요약 1건 연결됨';
const _unavailable = '이 판독 요약을 불러올 수 없어요.';
const _unknownId = 'c0fc949e-ff60-4874-ba9e-04c31d334537';
const _frameDelay = Duration(milliseconds: 350);

Widget _app({String? analysisId}) => MaterialApp(
      builder: (context, child) => MediaQuery(
        data:
            MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(1.5)),
        child: child!,
      ),
      home: CounselScreen(analysisId: analysisId),
    );

Future<void> _open(WidgetTester tester, {String? analysisId}) async {
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = const Size(390, 844);
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  await tester.pumpWidget(_app(analysisId: analysisId));
  await tester.pumpAndSettle();
}

Future<void> _tap(WidgetTester tester, Finder target) async {
  await tester.tap(target);
  await tester.pumpAndSettle();
}

Future<void> _enterWithoutSummary(WidgetTester tester) async {
  expect(find.text(_unlinked), findsOneWidget);
  await _tap(tester, find.byType(FilledButton));
  expect(find.text('판독 요약 없이 상담 중'), findsOneWidget);
  expect(find.text(_prompt), findsNothing);
  expect(find.textContaining(demoAnalysis.summary), findsNothing);
}

void main() {
  for (final persona in CounselPersona.values) {
    testWidgets('${persona.displayName} 상담에서 요약을 확인하고 해제한 뒤 다시 시작한다',
        (tester) async {
      await _open(tester);
      expect(find.text(_unlinked), findsOneWidget);
      await _tap(tester, find.widgetWithText(TextButton, '예시 연결'));
      expect(find.text(demoAnalysis.summary), findsOneWidget);
      await _tap(tester, find.text('이 요약 연결하기'));
      expect(find.text(_linked), findsOneWidget);

      final option = find.text(persona.displayName);
      await tester.ensureVisible(option);
      await tester.pumpAndSettle();
      await _tap(tester, option);
      expect(find.text(_linked), findsOneWidget);
      await _tap(tester, find.byType(FilledButton));
      expect(find.text(persona.displayName), findsOneWidget);
      expect(find.text('연결한 판독 요약 사용 중'), findsOneWidget);
      final summaryPrompt = find.descendant(
        of: find.byType(OutlinedButton).first,
        matching: find.text(_prompt),
      );
      await tester.tap(summaryPrompt);
      await tester.pump();
      await tester.pump(_frameDelay);
      expect(find.text('응답 수신 중'), findsOneWidget);
      expect(find.textContaining('함께 살펴볼까요?'), findsOneWidget);
      await tester.pump(_frameDelay);
      await tester.pump(_frameDelay);
      await tester.pumpAndSettle();
      expect(find.text('완료'), findsOneWidget);
      expect(find.text('함께 살펴볼까요? ${demoAnalysis.summary}'), findsOneWidget);

      await _tap(tester, find.byType(BackButton));
      expect(find.text(_linked), findsOneWidget);
      await _tap(tester, find.text('연결 해제'));
      await _enterWithoutSummary(tester);
    });
  }

  testWidgets('예시 요약을 미리 보고 취소하면 상담에 사용하지 않는다', (tester) async {
    await _open(tester);
    await _tap(tester, find.text('예시 연결'));
    expect(find.text(demoAnalysis.summary), findsOneWidget);
    await _tap(tester, find.text('취소'));
    expect(find.text(demoAnalysis.summary), findsNothing);
    await _enterWithoutSummary(tester);
  });

  testWidgets('전달받은 판독 ID를 미리 연결하고 외부 ID 변경을 반영한다', (tester) async {
    await _open(tester, analysisId: demoAnalysis.analysisId);
    expect(find.text(_linked), findsOneWidget);
    await tester.pumpWidget(_app(analysisId: _unknownId));
    await tester.pumpAndSettle();
    expect(find.text(_linked), findsNothing);
    expect(find.text(_unavailable), findsOneWidget);
    await tester.pumpWidget(_app());
    await tester.pumpAndSettle();
    expect(find.text(_unavailable), findsNothing);
    expect(find.text(_unlinked), findsOneWidget);
    await tester.pumpWidget(_app(analysisId: demoAnalysis.analysisId));
    await tester.pumpAndSettle();
    expect(find.text(_linked), findsOneWidget);
    await _tap(tester, find.byType(FilledButton));
    expect(find.text('연결한 판독 요약 사용 중'), findsOneWidget);
    expect(find.text(_prompt), findsOneWidget);
  });

  testWidgets('지원하지 않는 판독 ID는 예시로 대체하지 않고 해제 전까지 시작을 막는다', (tester) async {
    await _open(tester, analysisId: _unknownId);
    expect(find.text(_unavailable), findsOneWidget);
    expect(find.text(_linked), findsNothing);
    expect(find.textContaining(demoAnalysis.summary), findsNothing);
    expect(tester.widget<FilledButton>(find.byType(FilledButton)).onPressed,
        isNull);
    await _tap(tester, find.text('연결 해제'));
    expect(find.text(_unavailable), findsNothing);
    await _enterWithoutSummary(tester);
  });
}
