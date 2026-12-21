import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

/// A/B 의 done·report 에 들어 있는 hints 항목 하나 (docs/contracts.md).
typedef RecommendationHint = ({String kind, String keyword});

class RecommendationCard {
  const RecommendationCard({
    required this.kind,
    required this.title,
    required this.url,
    this.subtitle,
    this.description,
    this.imageUrl,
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
      imageUrl: json['image_url'] as String?,
      lat: (json['lat'] as num?)?.toDouble(),
      lng: (json['lng'] as num?)?.toDouble(),
    );
  }

  final String kind; // place 또는 gift
  final String title;
  final String url;
  final String? subtitle;
  final String? description;
  final String? imageUrl; // 상품 사진. 장소는 없다
  final double? lat; // place 만 좌표가 있다
  final double? lng;

  bool get isPlace => kind == 'place';

  /// D3 하단 버튼이 여는 주소. 장소는 좌표로 카카오맵을, 선물은 상품 페이지를 연다.
  Uri get externalUri {
    if (isPlace && lat != null && lng != null) {
      return Uri.parse(
          'https://map.kakao.com/link/map/${Uri.encodeComponent(title)},$lat,$lng');
    }
    return Uri.parse(url);
  }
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

/// 방을 열기 직전에 대화 권한이 사라졌다 (403). D1 은 목록을 다시 불러온다 (UC-07).
class ChatNotAllowed implements Exception {
  const ChatNotAllowed();
}

/// 토큰이 만료됐거나 무효다 (401). 같은 토큰으로 다시 시도해도 소용없으니 다시 로그인한다.
class SessionExpired implements Exception {
  const SessionExpired();
}

const demoSlowKeyword = '지연 시연';
const demoFailKeyword = '장애 시연';

/// token 이 있고 서버 주소가 정해져 있으면 서버를, 아니면 서버와 같은 합성 응답을 쓴다.
class DiscoveryClient {
  const DiscoveryClient({
    this.token,
    this.baseUrl = apiUrl,
    this.httpClient,
    this.timeout = const Duration(seconds: 3), // NF-05
    this.latency = const Duration(milliseconds: 400),
  });

  /// 상담·판독과 같은 서버 주소 (README 의 --dart-define=COUNSEL_API_URL).
  static const apiUrl = String.fromEnvironment('COUNSEL_API_URL');

  final String? token;
  final String baseUrl;
  final http.Client? httpClient; // 시험용
  final Duration timeout;
  final Duration latency;

  bool get connected => token != null && baseUrl.isNotEmpty;

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        'Authorization': 'Bearer $token',
      };

  Future<http.Response> _send(String method, String path, [Object? body]) {
    final client = httpClient ?? http.Client();
    final request = http.Request(method, Uri.parse('$baseUrl$path'))
      ..headers.addAll(_headers);
    if (body != null) request.body = jsonEncode(body);
    return client
        .send(request)
        .then(http.Response.fromStream)
        .whenComplete(() => httpClient == null ? client.close() : null);
  }

  Future<List<RecommendationCard>> recommend(RecommendationHint hint) async {
    try {
      final json = connected
          ? await _serverRecommend(hint).timeout(timeout)
          : await _demoRecommend(hint).timeout(timeout);
      return [
        for (final card in json['cards'] as List)
          RecommendationCard.fromJson(card as Map<String, dynamic>),
      ];
    } on Object {
      throw const DiscoveryUnavailable();
    }
  }

  Future<List<MatchItem>> matches() async {
    final Map<String, dynamic> json;
    if (connected) {
      final response = await _send('GET', '/v1/matches')
          .timeout(const Duration(seconds: 15));
      if (response.statusCode == 401) throw const SessionExpired();
      if (response.statusCode != 200) {
        throw StateError('matches ${response.statusCode}');
      }
      json =
          jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>;
    } else {
      await Future<void>.delayed(latency);
      json = _demoMatches;
    }
    return [
      for (final item in json['items'] as List)
        MatchItem.fromJson(item as Map<String, dynamic>)
    ];
  }

  /// C 의 POST /v1/rooms. 같은 매칭이면 기존 방 ID 가 온다.
  /// shortcut: C 의 공통 앱 클라이언트와 C4 화면이 생기면 그쪽 호출로 바꾼다.
  Future<String> openRoom(String matchId) async {
    if (!connected) {
      await Future<void>.delayed(latency);
      final item = (_demoMatches['items'] as List)
          .cast<Map<String, dynamic>>()
          .firstWhere((m) => m['id'] == matchId);
      if (item['can_chat'] != true) throw const ChatNotAllowed();
      return 'demo-room-$matchId';
    }
    final response = await _send('POST', '/v1/rooms', {'match_id': matchId})
        .timeout(const Duration(seconds: 15));
    if (response.statusCode == 401) throw const SessionExpired();
    if (response.statusCode == 403 || response.statusCode == 404) {
      throw const ChatNotAllowed();
    }
    if (response.statusCode != 200 && response.statusCode != 201) {
      throw StateError('rooms ${response.statusCode}');
    }
    return (jsonDecode(utf8.decode(response.bodyBytes))
        as Map<String, dynamic>)['id'] as String;
  }

  Future<Map<String, dynamic>> _serverRecommend(RecommendationHint hint) async {
    final response = await _send('POST', '/v1/recommendations',
        {'kind': hint.kind, 'keyword': hint.keyword});
    if (response.statusCode != 200) {
      throw StateError('recommendations ${response.statusCode}');
    }
    return jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>;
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
