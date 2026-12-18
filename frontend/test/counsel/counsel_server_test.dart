import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:lon_app/features/counsel/counsel_client.dart';
import 'package:lon_app/features/counsel/counsel_conversation_screen.dart';
import 'package:lon_app/features/counsel/counsel_persona.dart';

void main() {
  testWidgets('서버 상담은 같은 세션에서 새 턴으로 후속 질문을 보낸다', (tester) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(390, 844);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetViewInsets);
    final prompts = <String>[];
    final ids = <String>{};
    final server = MockClient((request) async {
      expect(request.headers['Authorization'], 'Bearer test');
      expect(request.url.path, '/v1/sessions/session-7/turns');
      final body = jsonDecode(utf8.decode(request.bodyBytes));
      prompts.add(body['text']);
      final id = body['turn_id'];
      ids.add(id);
      final reply = prompts.length == 1
          ? '마음이 복잡했겠어요.\n\n어떤 상황인가요?'
          : '이야기해 줘서 고마워요.\n\n약속 시간을 정해 보세요.';
      return http.Response.bytes(
          utf8.encode(
            'event: delta\ndata: ${jsonEncode({
                  'turn_id': id,
                  'text': reply
                })}\n\n'
            'event: done\ndata: ${jsonEncode({
                  'turn_id': id,
                  'hints': []
                })}\n\n',
          ),
          200);
    });
    await http.runWithClient(() async {
      await tester.pumpWidget(MaterialApp(
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context)
              .copyWith(textScaler: TextScaler.linear(1.5)),
          child: child!,
        ),
        home: const CounselConversationScreen(
          client: CounselClient(token: 'test'),
          session: (
            id: 'session-7',
            persona: CounselPersona.luvAndNot,
            analysis: null
          ),
        ),
      ));
      tester.view.viewInsets = const FakeViewPadding(bottom: 300);
      await tester.pumpAndSettle();
      expect(tester.getSize(find.byTooltip('보내기')).height,
          greaterThanOrEqualTo(48));
      for (final text in ['친구와 약속을 잡고 싶어요', '주말에요']) {
        await tester.enterText(find.byType(TextField), text);
        await tester.tap(find.byTooltip('보내기'));
        await tester.pumpAndSettle();
      }
      expect(tester.getBottomRight(find.byTooltip('보내기')).dy,
          lessThanOrEqualTo(544));
      expect(tester.getBottomRight(find.text('약속 시간을 정해 보세요.')).dy,
          lessThanOrEqualTo(tester.getTopLeft(find.byType(TextField)).dy));
      expect(find.text('낫'), findsWidgets);
      expect(prompts, ['친구와 약속을 잡고 싶어요', '주말에요']);
      expect(ids, hasLength(2));
      expect(find.text('약속 시간을 정해 보세요.'), findsOneWidget);
    }, () => server);
  });
}
