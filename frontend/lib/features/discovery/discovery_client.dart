import 'dart:async';

/// A/B 의 done·report 에 들어 있는 hints 항목 하나 (docs/contracts.md).
typedef RecommendationHint = ({String kind, String keyword});

class RecommendationCard {
  const RecommendationCard({
    required this.kind,
    required this.title,
    required this.url,
    this.subtitle,
    this.description,
    this.lat,
    this.lng,
  });

  factory RecommendationCard.fromJson(Map<String, dynamic> json) {
    return RecommendationCard(
      kind: json['kind'] as String,
      title: json['title'] as String,
      url: json['url'] as String,
      subtitle: json['subtitle'] as String?,
      description: json['description'] as String?,
      lat: (json['lat'] as num?)?.toDouble(),
      lng: (json['lng'] as num?)?.toDouble(),
    );
  }

  final String kind; // place 또는 gift
  final String title;
  final String url;
  final String? subtitle;
  final String? description;
  final double? lat; // place 만 좌표가 있다
  final double? lng;

  bool get isPlace => kind == 'place';
}

class MatchItem {
  const MatchItem(
      {required this.id, required this.nickname, required this.canChat});

  factory MatchItem.fromJson(Map<String, dynamic> json) {
    return MatchItem(
      id: json['id'] as String,
      nickname: json['nickname'] as String,
      canChat: json['can_chat'] as bool,
    );
  }

  final String id;
  final String nickname;
  final bool canChat;
}

/// 검색 실패 또는 시간 초과. 화면은 해당 추천 묶음만 재시도 상태로 둔다.
class DiscoveryUnavailable implements Exception {
  const DiscoveryUnavailable();
}

const demoSlowKeyword = '지연 시연';
const demoFailKeyword = '장애 시연';

/// 서버 discovery 모듈과 같은 합성 응답을 돌려준다.
/// shortcut: HTTP 패키지 없이 모의 응답만 쓴다. 공통 앱 클라이언트(C)가 생기면 같은 JSON 을 서버에서 받는다.
class DiscoveryClient {
  const DiscoveryClient({
    this.timeout = const Duration(seconds: 3), // NF-05
    this.latency = const Duration(milliseconds: 400),
  });

  final Duration timeout;
  final Duration latency;

  Future<List<RecommendationCard>> recommend(RecommendationHint hint) async {
    try {
      final json = await _demoRecommend(hint).timeout(timeout);
      return [
        for (final card in json['cards'] as List)
          RecommendationCard.fromJson(card as Map<String, dynamic>),
      ];
    } on Object {
      throw const DiscoveryUnavailable();
    }
  }

  Future<List<MatchItem>> matches() async {
    await Future<void>.delayed(latency);
    return [
      for (final item in _demoMatches['items'] as List)
        MatchItem.fromJson(item as Map<String, dynamic>)
    ];
  }

  Future<Map<String, dynamic>> _demoRecommend(RecommendationHint hint) async {
    await Future<void>.delayed(hint.keyword == demoSlowKeyword
        ? const Duration(seconds: 10)
        : latency);
    if (hint.keyword == demoFailKeyword) throw StateError('합성 공급자 장애');
    final cards = (_demoCards[hint.keyword] ?? const [])
        .where((card) => card['kind'] == hint.kind)
        .toList();
    return {'cards': cards};
  }
}

const _demoCards = <String, List<Map<String, dynamic>>>{
  '성수동 디저트': [
    {
      'kind': 'place',
      'title': '오후의 정원',
      'subtitle': '성수동 · 디저트 카페',
      'description': '햇살이 드는 창가에서 케이크를 나눠 먹으며 여유롭게 대화하기 좋은 곳이에요.',
      'url': 'https://example.org/place/1',
      'lat': 37.5446,
      'lng': 127.0559,
    },
  ],
  '화해 꽃다발': [
    {
      'kind': 'gift',
      'title': '봄빛 미니 꽃다발',
      'subtitle': '꽃 · 미니 꽃다발',
      'description': '연분홍 튤립과 크림색 라넌큘러스를 한 손에 쏙 들어오는 크기로 묶었어요.',
      'url': 'https://example.org/gift/1',
    },
  ],
};

// 테스트 계정 7 기준 (서버 service.DEMO_MATCHES, C 의 match_access.py 와 같은 ID).
const _demoMatches = <String, dynamic>{
  'items': [
    {
      'id': '11111111-1111-4111-8111-111111111111',
      'nickname': '테스터8',
      'can_chat': true,
    },
    {
      'id': '22222222-2222-4222-8222-222222222222',
      'nickname': '테스터8',
      'can_chat': false,
    },
    {
      'id': '33333333-3333-4333-8333-333333333333',
      'nickname': '테스터8',
      'can_chat': true,
    },
  ],
};
