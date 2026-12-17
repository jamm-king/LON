import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:lon_app/features/counsel/counsel_client.dart';
import 'package:lon_app/features/counsel/counsel_conversation_screen.dart';
import 'package:lon_app/features/counsel/counsel_demo.dart'
    show counselExamples;
import 'package:lon_app/features/counsel/counsel_expression.dart';
import 'package:lon_app/features/counsel/counsel_persona.dart';
import 'package:lon_app/features/counsel/counsel_portrait.dart';

const _frameDelay = Duration(milliseconds: 350);

Future<void> _open(
  WidgetTester tester,
  CounselPersona persona, {
  bool reduceMotion = false,
}) async {
  tester.view.devicePixelRatio = 1;
  tester.view.physicalSize = const Size(390, 844);
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);

  await tester.pumpWidget(
    MaterialApp(
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(
          textScaler: TextScaler.linear(1.5),
          disableAnimations: reduceMotion,
        ),
        child: child!,
      ),
      home: CounselConversationScreen(
        client: const CounselClient(),
        session: (id: 'test-session', persona: persona, analysis: null),
      ),
    ),
  );
}

void _expectPortraits(WidgetTester tester, List<String> expected) {
  final portraits = find.descendant(
    of: find.byType(ListView),
    matching: find.byType(Image),
  );
  expect(
    tester.widgetList<Image>(portraits).map(
          (image) => (image.image as AssetImage).assetName,
        ),
    orderedEquals(
        expected.map((name) => 'assets/counsel/expressions/$name.webp')),
  );
}

Future<void> _send(WidgetTester tester, String label) async {
  await tester.tap(find.text(label));
  await tester.pump();
  // Both text fragments are visible before the terminal event arrives.
  await tester.pump(_frameDelay);
  await tester.pump(_frameDelay);
  expect(find.text('응답 수신 중'), findsOneWidget);
}

Future<void> _finish(WidgetTester tester) async {
  await tester.pump(_frameDelay);
  await tester.pumpAndSettle();
  expect(find.text('응답 수신 중'), findsNothing);
}

void main() {
  testWidgets('상담 예시에서 듀오의 여덟 표정과 동작 줄이기 설정을 확인한다', (tester) async {
    await _open(tester, CounselPersona.luvAndNot, reduceMotion: true);
    for (final prompt in counselExamples.keys) {
      final button = find.widgetWithText(OutlinedButton, prompt);
      await tester.scrollUntilVisible(button, 180);
      await tester.pumpAndSettle();
      expect(tester.getSize(button).height, greaterThanOrEqualTo(48));
      await _send(tester, prompt);
      await _finish(tester);
      final portraits =
          tester.widgetList<CounselPortrait>(find.byType(CounselPortrait));
      final expression = portraits.last.expression;
      expect(expression, isNot(CounselExpression.neutral));
      expect(
          portraits.map((item) => item.expression), everyElement(expression));
      expect(portraits.map((item) => item.character), [
        CounselCharacter.luv,
        CounselCharacter.not,
        counselExamples[prompt]!.speaker,
      ]);
      final label =
          '${counselExamples[prompt]!.speaker.displayName}, ${expression.label} 표정';
      expect(find.bySemanticsLabel(RegExp(label)), findsOneWidget);
      final transitions = find.descendant(
        of: find.byType(CounselPortrait),
        matching: find.byType(AnimatedSwitcher),
      );
      for (final transition
          in tester.widgetList<AnimatedSwitcher>(transitions)) {
        expect(transition.duration, Duration.zero);
      }
      await tester.tap(find.text('시연 선택으로 돌아가기'));
      await tester.pumpAndSettle();
    }
  });

  testWidgets('듀오는 턴별로 화자와 표정을 유지하고 초기화하면 기록을 지운다', (tester) async {
    await _open(tester, CounselPersona.luvAndNot);
    await _send(tester, '정상 흐름 시작');
    expect(find.text('어떤 시간대에 만나고 싶으세요?'), findsOneWidget);
    _expectPortraits(tester, ['not-neutral']);
    await _finish(tester);
    expect(find.text('낫'), findsWidgets);
    expect(find.text('완료'), findsOneWidget);
    _expectPortraits(tester, ['not-thinking']);

    await _send(tester, '답변 보내기 · $demoAnswer');
    _expectPortraits(tester, ['not-thinking', 'luv-neutral']);
    await _finish(tester);
    expect(find.text('러브'), findsWidgets);
    expect(find.text('완료'), findsNWidgets(2));
    _expectPortraits(tester, ['not-thinking', 'luv-cheer']);

    await tester.tap(find.text('시연 선택으로 돌아가기'));
    await tester.pumpAndSettle();
    expect(find.text('정상 흐름 시작'), findsOneWidget);
    expect(find.text('완료'), findsNothing);
    _expectPortraits(tester, []);

    await _send(tester, '스트림 중단 시연');
    _expectPortraits(tester, ['not-neutral']);
    await _finish(tester);
    expect(find.text('미완료'), findsOneWidget);
    expect(find.textContaining('먼저 확인해 보세요.'), findsOneWidget);
    _expectPortraits(tester, ['not-neutral']);
  });

  for (final persona in [CounselPersona.ppiyagi, CounselPersona.mongle]) {
    testWidgets('${persona.displayName}는 같은 화자로 고민에서 응원으로 바뀐다', (tester) async {
      final id = persona.id;
      await _open(tester, persona);
      await _send(tester, '정상 흐름 시작');
      _expectPortraits(tester, ['$id-neutral']);
      await _finish(tester);
      _expectPortraits(tester, ['$id-thinking']);

      await _send(tester, '답변 보내기 · $demoAnswer');
      _expectPortraits(tester, ['$id-thinking', '$id-neutral']);
      await _finish(tester);
      _expectPortraits(tester, ['$id-thinking', '$id-cheer']);
    });
  }
}
