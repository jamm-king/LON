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
    final prompts = <String>[];
    final ids = <String>{};
    final server = MockClient((request) async {
      expect(request.headers['Authorization'], 'Bearer test');
      expect(request.url.path, '/v1/sessions/session-7/turns');
      final body = jsonDecode(utf8.decode(request.bodyBytes));
      prompts.add(body['text']);
      final id = body['turn_id'];
      ids.add(id);
      final reply = prompts.length == 1 ? '어떤 상황인가요?' : '약속 시간을 정해 보세요.';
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
      await tester.pumpWidget(const MaterialApp(
        home: CounselConversationScreen(
          client: CounselClient(token: 'test'),
          session: (
            id: 'session-7',
            persona: CounselPersona.mongle,
            analysis: null
          ),
        ),
      ));
      for (final text in ['친구와 약속을 잡고 싶어요', '주말에요']) {
        await tester.enterText(find.byType(TextField), text);
        await tester.tap(find.byTooltip('보내기'));
        await tester.pumpAndSettle();
      }
      expect(prompts, ['친구와 약속을 잡고 싶어요', '주말에요']);
      expect(ids, hasLength(2));
      expect(find.text('약속 시간을 정해 보세요.'), findsOneWidget);
    }, () => server);
  });
}
