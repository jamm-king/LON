// 실행: frontend 폴더에서 dart run test/discovery/discovery_client_test.dart
import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import '../../lib/features/discovery/discovery_client.dart';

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

Future<void> main() async {
  const client = DiscoveryClient(
      latency: Duration.zero, timeout: Duration(milliseconds: 50));

  final place = await client.recommend((kind: 'place', keyword: '성수동 디저트'));
  check(
    '장소 카드는 제목과 좌표를 가진다',
    place.length == 1 &&
        place.first.isPlace &&
        place.first.title == '오후의 정원' &&
        place.first.lat != null,
    place,
  );

  final gift = await client.recommend((kind: 'gift', keyword: '화해 꽃다발'));
  check('선물 카드는 좌표가 없다',
      gift.length == 1 && !gift.first.isPlace && gift.first.lat == null, gift);

  final wrongKind = await client.recommend((kind: 'gift', keyword: '성수동 디저트'));
  check('키워드가 있어도 종류가 다르면 빈 목록', wrongKind.isEmpty, wrongKind);

  final unknown = await client.recommend((kind: 'place', keyword: '없는 키워드'));
  check('결과가 없으면 빈 목록', unknown.isEmpty, unknown);

  final watch = Stopwatch()..start();
  final slow =
      await caught(client.recommend((kind: 'place', keyword: demoSlowKeyword)));
  check(
    '공급자가 늦으면 시간 제한 안에 DiscoveryUnavailable',
    slow is DiscoveryUnavailable && watch.elapsed < const Duration(seconds: 2),
    slow,
  );

  final failed =
      await caught(client.recommend((kind: 'place', keyword: demoFailKeyword)));
  check('공급자 장애는 DiscoveryUnavailable', failed is DiscoveryUnavailable, failed);

  final matches = await client.matches();
  check(
    '매칭 목록은 허용 2개와 거절 1개',
    matches.length == 3 && matches.where((m) => m.canChat).length == 2,
    matches.map((m) => (m.nickname, m.canChat)).toList(),
  );

  final json =
      MatchItem.fromJson({'id': 'm1', 'nickname': '서윤', 'can_chat': false});
  check(
      '서버 JSON 의 can_chat 을 canChat 으로 읽는다', json.id == 'm1' && !json.canChat);

  // --- 서버 모드: 실제 HTTP 대신 MockClient 로 요청과 응답을 확인한다 ---
  final requests = <http.Request>[];
  final server = DiscoveryClient(
    token: 't7',
    baseUrl: 'http://api.test',
    httpClient: MockClient((request) async {
      requests.add(request);
      // 서버(FastAPI)처럼 charset 없이 보낸다. 클라이언트가 UTF-8 로 읽어야 한다.
      const json = {'content-type': 'application/json'};
      return switch (request.url.path) {
        '/v1/recommendations' => jsonDecode(request.body)['keyword'] == '장애'
            ? http.Response('{"code":"RECOMMENDATION_UNAVAILABLE"}', 503)
            : http.Response.bytes(
                utf8.encode(jsonEncode({
                  'cards': [
                    {
                      'kind': 'gift',
                      'title': '꽃다발',
                      'url': 'https://shop.test/1',
                      'image_url': 'https://img.test/1.jpg'
                    }
                  ]
                })),
                200,
                headers: json),
        '/v1/matches' => http.Response.bytes(
            utf8.encode(jsonEncode({
              'items': [
                {'id': 'm1', 'nickname': '서윤', 'can_chat': true}
              ]
            })),
            200,
            headers: json),
        '/v1/rooms' => jsonDecode(request.body)['match_id'] == 'm1'
            ? http.Response('{"id":"r1"}', 201)
            : http.Response('{"code":"CHAT_NOT_ALLOWED"}', 403),
        _ => http.Response('', 404),
      };
    }),
  );

  final serverCards = await server.recommend((kind: 'gift', keyword: '화해 꽃다발'));
  final sent = requests.last;
  check(
    '서버 추천은 토큰과 hints 항목만 보낸다',
    sent.headers['Authorization'] == 'Bearer t7' &&
        jsonDecode(sent.body).keys.toSet().containsAll({'kind', 'keyword'}) &&
        (jsonDecode(sent.body) as Map).length == 2,
    sent.body,
  );
  check('서버 카드의 image_url 을 읽는다',
      serverCards.single.imageUrl == 'https://img.test/1.jpg', serverCards);

  final unavailable =
      await caught(server.recommend((kind: 'place', keyword: '장애')));
  check('서버 503 은 DiscoveryUnavailable', unavailable is DiscoveryUnavailable,
      unavailable);

  final serverMatches = await server.matches();
  check('서버 매칭 목록', serverMatches.single.nickname == '서윤', serverMatches);

  check('허용 매칭은 방 ID 를 돌려준다', await server.openRoom('m1') == 'r1');
  final refused = await caught(server.openRoom('m2'));
  check('403 은 ChatNotAllowed', refused is ChatNotAllowed, refused);

  final expired = DiscoveryClient(
    token: 'old',
    baseUrl: 'http://api.test',
    httpClient: MockClient((_) async => http.Response('', 401)),
  );
  final expiredList = await caught(expired.matches());
  final expiredRoom = await caught(expired.openRoom('m1'));
  check(
      '401 은 SessionExpired (목록·방 열기)',
      expiredList is SessionExpired && expiredRoom is SessionExpired,
      [expiredList, expiredRoom]);

  final demoRefused =
      await caught(client.openRoom('22222222-2222-4222-8222-222222222222'));
  check('합성 모드도 불허 매칭은 ChatNotAllowed', demoRefused is ChatNotAllowed);

  const placeCard = RecommendationCard(
      kind: 'place', title: '오후의 정원', url: 'https://x', lat: 37.5, lng: 127.0);
  check(
    '장소는 좌표로 카카오맵 링크를 연다',
    placeCard.externalUri.toString() ==
        'https://map.kakao.com/link/map/%EC%98%A4%ED%9B%84%EC%9D%98%20%EC%A0%95%EC%9B%90,37.5,127.0',
    placeCard.externalUri,
  );
  check('선물은 상품 주소를 연다',
      serverCards.single.externalUri.toString() == 'https://shop.test/1');
}
