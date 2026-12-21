import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:lon_app/features/counsel/counsel_client.dart';
import 'package:lon_app/features/counsel/counsel_conversation_screen.dart';
import 'package:lon_app/features/counsel/counsel_persona.dart';
import 'package:lon_app/features/discovery/recommendation_cards.dart';

void main() {
  testWidgets('완료된 상담 아래에 유효한 추천만 한 번 표시하고 상담 토큰을 전달한다', (tester) async {
    final searches = <http.Request>[];
    final server = MockClient((request) async {
      if (request.url.path == '/v1/recommendations') {
        searches.add(request);
        return http.Response('{"cards":[]}', 200);
      }
      final id = jsonDecode(utf8.decode(request.bodyBytes))['turn_id'];
      final done = jsonEncode({
        'turn_id': id,
        'hints': [
          {'kind': 'place', 'keyword': '성수동 디저트'},
          {'kind': 'place', 'keyword': '성수동 디저트'},
          {'kind': 'unknown', 'keyword': '잘못된 종류'},
          {'kind': 'gift', 'keyword': ' '},
          null,
        ],
      });
      return http.Response.bytes(
          utf8.encode(
              'event: delta\ndata: {"turn_id":"$id","text":"함께 가 보세요."}\n\n'
              'event: done\ndata: $done\n\n'),
          200);
    });
    await http.runWithClient(() async {
      await tester.pumpWidget(const MaterialApp(
        home: CounselConversationScreen(
          client: CounselClient(token: 'test'),
          session: (
            id: 'session-7',
            persona: CounselPersona.luvAndNot,
            analysis: null
          ),
        ),
      ));
      await tester.enterText(find.byType(TextField), '성수동 카페 추천해 줘');
      await tester.tap(find.byTooltip('보내기'));
      await tester.pumpAndSettle();
      final cards =
          tester.widget<RecommendationCards>(find.byType(RecommendationCards));
      expect(cards.client.token, 'test');
      expect(cards.hints, [(kind: 'place', keyword: '성수동 디저트')]);
      expect(find.text('함께 가 보세요.'), findsOneWidget);
      await tester.pump(const Duration(seconds: 1));
      if (cards.client.connected) {
        expect(searches.single.headers['Authorization'], 'Bearer test');
        expect(jsonDecode(utf8.decode(searches.single.bodyBytes)),
            {'kind': 'place', 'keyword': '성수동 디저트'});
      } else {
        expect(find.text('오후의 정원'), findsOneWidget);
      }
    }, () => server);
  });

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

  for (final interruption in ['error', 'EOF']) {
    testWidgets('$interruption 중단 후 같은 ID로 재생하고 기존 말풍선을 교체한다', (tester) async {
      final requests = <String>[];
      final server = MockClient.streaming((request, stream) async {
        final body = await stream.bytesToString();
        if (request.url.path == '/v1/sessions') {
          expect(jsonDecode(body)['analysis_id'], 'server-id');
          return http.StreamedResponse(
              Stream.value(utf8.encode('{"id":"linked"}')), 201);
        }
        expect(request.url.path, '/v1/sessions/linked/turns');
        requests.add(body);
        final id = jsonDecode(body)['turn_id'];
        final frames = [
          'event: delta\ndata: {"turn_id":"$id","text":"토요일 "}',
          if (requests.length == 1 && interruption == 'error')
            'event: error\ndata: {}',
          if (requests.length > 1) ...[
            'event: delta\ndata: {"turn_id":"$id","text":"오후에 만나요."}',
            'event: done\ndata: {"turn_id":"$id","hints":[]}',
          ],
        ];
        final chunks = Stream.fromIterable(frames)
            .map((frame) => utf8.encode('$frame\n\n'));
        return http.StreamedResponse(chunks, 200);
      });
      await http.runWithClient(() async {
        const client = CounselClient(token: 'test');
        final session = await client.createSession(CounselPersona.mongle,
            analysisId: 'server-id');
        expect(session.analysis?.analysisId, 'server-id');
        await tester.pumpWidget(MaterialApp(
            home: CounselConversationScreen(client: client, session: session)));
        await tester.enterText(find.byType(TextField), '언제 볼까요?');
        await tester.tap(find.byTooltip('보내기'));
        await tester.pumpAndSettle();
        // Allow the HTTP byte stream to close outside the widget frame clock.
        await tester.runAsync(() => Future<void>.delayed(Duration.zero));
        await tester.pumpAndSettle();
        expect(find.text('미완료'), findsOneWidget);
        expect(find.text('토요일 '), findsOneWidget);
        await tester.tap(find.text('답변 다시 받기'));
        await tester.pumpAndSettle();
        expect(requests, hasLength(2));
        expect(requests.first, requests.last);
        expect(find.text('언제 볼까요?'), findsOneWidget);
        expect(find.text('토요일 오후에 만나요.'), findsOneWidget);
        expect(find.text('미완료'), findsNothing);
        expect(find.text('완료'), findsOneWidget);
      }, () => server);
    });
  }
}
