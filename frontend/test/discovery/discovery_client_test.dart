// 실행: frontend 폴더에서 dart run test/discovery/discovery_client_test.dart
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
    '매칭 목록은 허용 1개와 거절 1개',
    matches.length == 2 && matches.first.canChat && !matches.last.canChat,
    matches.map((m) => (m.nickname, m.canChat)).toList(),
  );

  final json =
      MatchItem.fromJson({'id': 'm1', 'nickname': '서윤', 'can_chat': false});
  check(
      '서버 JSON 의 can_chat 을 canChat 으로 읽는다', json.id == 'm1' && !json.canChat);
}
