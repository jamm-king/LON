// 실행: frontend 폴더에서 flutter test test/discovery
// W6D 디자인 기준대로 모바일 폭 390, 글자 크기 150% 에서 D1~D3 상태를 확인한다.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:lon_app/features/discovery/discovery_client.dart';
import 'package:lon_app/features/discovery/match_list.dart';
import 'package:lon_app/features/discovery/recommendation_cards.dart';

const _fast = DiscoveryClient(latency: Duration.zero);

Widget _app(Widget child) => MaterialApp(
      builder: (context, inner) => MediaQuery(
        data: MediaQuery.of(context)
            .copyWith(textScaler: const TextScaler.linear(1.5)),
        child: inner!,
      ),
      home: child,
    );

void _phone(WidgetTester tester) {
  tester.view.physicalSize = const Size(390, 844);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
}

void main() {
  testWidgets('D1: 대화 가능 여부를 구분하고 허용 매칭만 방을 연다', (tester) async {
    _phone(tester);
    final opened = <String>[];
    await tester.pumpWidget(_app(Scaffold(
      body: MatchList(
        client: _fast,
        onRoomOpened: (context, match, roomId) => opened.add(roomId),
      ),
    )));
    await tester.pumpAndSettle();

    expect(find.text('대화 가능'), findsNWidgets(2));
    expect(find.text('대화할 수 없어요'), findsOneWidget);
    final buttons = tester
        .widgetList<FilledButton>(find.widgetWithText(FilledButton, '대화 시작'))
        .toList();
    expect(buttons.where((b) => b.onPressed == null), hasLength(1));

    await tester.tap(find.widgetWithText(FilledButton, '대화 시작').first);
    await tester.pumpAndSettle();
    expect(opened, ['demo-room-11111111-1111-4111-8111-111111111111']);
    expect(tester.takeException(), isNull);
  });

  testWidgets('D1: 빈 목록과 통신 실패를 구분한다', (tester) async {
    _phone(tester);
    DiscoveryClient server(http.Response response) => DiscoveryClient(
          token: 't',
          baseUrl: 'http://api.test',
          httpClient: MockClient((_) async => response),
        );

    await tester.pumpWidget(_app(Scaffold(
        body: MatchList(client: server(http.Response('{"items":[]}', 200))))));
    await tester.pumpAndSettle();
    expect(find.text('아직 매칭된 상대가 없어요'), findsOneWidget);

    await tester.pumpWidget(_app(Scaffold(
        body: MatchList(
            key: const ValueKey('fail'),
            client: server(http.Response('', 500))))));
    await tester.pumpAndSettle();
    expect(find.text('매칭 목록을 불러오지 못했어요'), findsOneWidget);
    expect(find.text('다시 시도'), findsOneWidget);
  });

  testWidgets('D1: 401 이면 실패 화면 대신 로그인 만료를 알린다', (tester) async {
    _phone(tester);
    var expired = 0;
    await tester.pumpWidget(_app(Scaffold(
      body: MatchList(
        client: DiscoveryClient(
          token: 'old',
          baseUrl: 'http://api.test',
          httpClient: MockClient((_) async => http.Response('', 401)),
        ),
        onSessionExpired: () => expired++,
      ),
    )));
    await tester.pumpAndSettle();
    expect(expired, 1);
    expect(find.text('로그인이 만료됐어요. 다시 로그인해 주세요.'), findsOneWidget);
    expect(find.text('다시 시도'), findsNothing);

    // 목록은 받았는데 방을 열 때 만료된 경우
    await tester.pumpWidget(_app(Scaffold(
      body: MatchList(
        key: const ValueKey('room'),
        client: DiscoveryClient(
          token: 'old',
          baseUrl: 'http://api.test',
          httpClient: MockClient((request) async => request.url.path ==
                  '/v1/rooms'
              ? http.Response('', 401)
              : http.Response(
                  '{"items":[{"id":"m1","nickname":"seo","can_chat":true}]}',
                  200)),
        ),
        onSessionExpired: () => expired++,
      ),
    )));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, '대화 시작'));
    await tester.pumpAndSettle();
    expect(expired, 2);
    expect(find.text('로그인이 만료됐어요. 다시 로그인해 주세요.'), findsOneWidget);
  });

  testWidgets('D1: 방을 열기 직전 권한이 사라지면 목록을 다시 불러온다', (tester) async {
    _phone(tester);
    var matchCalls = 0;
    final client = DiscoveryClient(
      token: 't',
      baseUrl: 'http://api.test',
      httpClient: MockClient((request) async {
        if (request.url.path == '/v1/rooms') {
          return http.Response('{"code":"CHAT_NOT_ALLOWED"}', 403);
        }
        matchCalls++;
        final canChat = matchCalls == 1;
        return http.Response(
            '{"items":[{"id":"m1","nickname":"A","can_chat":$canChat}]}', 200);
      }),
    );
    await tester.pumpWidget(_app(Scaffold(body: MatchList(client: client))));
    await tester.pumpAndSettle();

    await tester.tap(find.widgetWithText(FilledButton, '대화 시작'));
    await tester.pumpAndSettle();

    expect(matchCalls, 2);
    expect(find.text('대화할 수 없어요'), findsOneWidget);
    expect(find.textContaining('목록을 새로 고쳤어요'), findsOneWidget);
  });

  testWidgets('D2: 키워드마다 따로 표시하고 실패한 묶음만 다시 검색한다', (tester) async {
    _phone(tester);
    await tester.pumpWidget(_app(const Scaffold(
      body: SingleChildScrollView(
        child: RecommendationCards(
          client: _fast,
          hints: [
            (kind: 'place', keyword: '성수동 디저트'),
            (kind: 'gift', keyword: demoFailKeyword),
            (kind: 'gift', keyword: '없는 선물'),
          ],
        ),
      ),
    )));
    await tester.pumpAndSettle();

    expect(find.text('오후의 정원'), findsOneWidget);
    expect(find.textContaining('불러오지 못했어요'), findsOneWidget);
    expect(find.textContaining('추천이 아직 없어요'), findsOneWidget);

    await tester.tap(find.text('다시 검색'));
    await tester.pump();
    expect(find.text('오후의 정원'), findsOneWidget); // 다른 카드는 그대로
    await tester.pumpAndSettle();
    expect(find.textContaining('불러오지 못했어요'), findsOneWidget);
  });

  testWidgets('D2 → D3: 상세를 닫으면 원래 화면으로 돌아온다', (tester) async {
    _phone(tester);
    await tester.pumpWidget(_app(const Scaffold(
      body: SingleChildScrollView(
        child: RecommendationCards(
          client: _fast,
          hints: [
            (kind: 'place', keyword: '성수동 디저트'),
            (kind: 'gift', keyword: '화해 꽃다발'),
          ],
        ),
      ),
    )));
    await tester.pumpAndSettle();

    await tester.tap(find.text('봄빛 미니 꽃다발'));
    await tester.pumpAndSettle();
    expect(find.text('추천 선물'), findsOneWidget);
    expect(find.text('상품 상세 보기'), findsOneWidget);
    expect(find.text('가격과 재고는 판매처에서 확인해 주세요.'), findsOneWidget);

    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('봄빛 미니 꽃다발'), findsOneWidget);

    await tester.tap(find.text('오후의 정원'));
    await tester.pumpAndSettle();
    expect(find.text('추천 장소'), findsOneWidget);
    expect(find.text('지도에서 보기'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('D2: hints 가 없으면 아무것도 그리지 않는다', (tester) async {
    await tester.pumpWidget(_app(
        const Scaffold(body: RecommendationCards(client: _fast, hints: []))));
    expect(find.text('이번 약속에 어울리는 추천'), findsNothing);
  });
}
