import 'dart:convert';
import 'dart:math';

import 'package:http/http.dart' as http;

import '../discovery/discovery_client.dart' show RecommendationHint;
import 'counsel_demo.dart';
import 'counsel_persona.dart';

export 'counsel_demo.dart' show demoOpening, demoAnswer, demoInterruptedOpening;

enum CounselTurnStatus { streaming, complete, incomplete }

typedef CounselTurnUpdate = ({
  String text,
  CounselTurnStatus status,
  List<RecommendationHint> hints,
});

const noHints = <RecommendationHint>[];

List<RecommendationHint> _parseHints(List<dynamic> raw) {
  final hints = <RecommendationHint>{};
  for (final item in raw) {
    if (item case {'kind': String kind, 'keyword': String keyword}) {
      final value = keyword.trim();
      if ((kind == 'place' || kind == 'gift') &&
          value.isNotEmpty &&
          value.runes.length <= 50) {
        hints.add((kind: kind, keyword: value));
      }
    }
  }
  return hints.isEmpty ? noHints : List.unmodifiable(hints);
}

typedef CounselSession = ({
  String id,
  CounselPersona persona,
  CounselAnalysis? analysis,
});

class CounselAnalysisUnavailable implements Exception {
  const CounselAnalysisUnavailable([this.code = 'ANALYSIS_UNAVAILABLE']);
  final String code;
}

class CounselClient {
  const CounselClient({this.token});

  static const api = String.fromEnvironment('COUNSEL_API_URL');
  final String? token;
  bool get connected => token != null;

  static Future<CounselClient> login(String email, String password) async {
    final response = await http
        .post(
          Uri.parse('$api/auth/login'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'email': email.trim(), 'password': password}),
        )
        .timeout(const Duration(seconds: 15));
    if (response.statusCode != 200) throw const FormatException('Login failed');
    return CounselClient(
        token: jsonDecode(response.body)['access_token'] as String);
  }

  Map<String, String> get _headers => {
        'Content-Type': 'application/json',
        'Authorization': 'Bearer $token',
      };

  Future<CounselSession> createSession(
    CounselPersona persona, {
    String? analysisId,
  }) async {
    if (!connected &&
        analysisId != null &&
        analysisId != demoAnalysis.analysisId) {
      throw const CounselAnalysisUnavailable();
    }
    if (connected) {
      final response = await http
          .post(
            Uri.parse('$api/v1/sessions'),
            headers: _headers,
            body: jsonEncode({
              'persona_id': persona.id,
              if (analysisId != null) 'analysis_id': analysisId
            }),
          )
          .timeout(const Duration(seconds: 15));
      if (response.statusCode != 201) {
        throw CounselAnalysisUnavailable(
            jsonDecode(response.body)['code'] as String);
      }
      return (
        id: jsonDecode(response.body)['id'] as String,
        persona: persona,
        analysis:
            analysisId == null ? null : (analysisId: analysisId, summary: ''),
      );
    }
    final random = Random.secure();
    final bytes = List.generate(16, (_) => random.nextInt(256));
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    final hex =
        bytes.map((byte) => byte.toRadixString(16).padLeft(2, '0')).join();
    final id = [
      hex.substring(0, 8),
      hex.substring(8, 12),
      hex.substring(12, 16),
      hex.substring(16, 20),
      hex.substring(20),
    ].join('-');
    return (
      id: id,
      persona: persona,
      analysis: analysisId == null ? null : demoAnalysis,
    );
  }

  Stream<CounselTurnUpdate> sendTurn({
    required CounselSession session,
    required String text,
    required String turnId,
    bool retry = false,
  }) {
    return readCounselTurn(
      connected
          ? _serverStream(session.id, text, turnId)
          : _demoStream(text, turnId, session.analysis, retry),
      turnId: turnId,
    );
  }

  Stream<List<int>> _serverStream(
      String id, String text, String turnId) async* {
    final client = http.Client();
    try {
      final request =
          http.Request('POST', Uri.parse('$api/v1/sessions/$id/turns'))
            ..headers.addAll(_headers)
            ..body = jsonEncode({'turn_id': turnId, 'text': text});
      final response =
          await client.send(request).timeout(const Duration(seconds: 65));
      if (response.statusCode != 200) {
        if (response.statusCode >= 500) {
          // An unavailable server must not overwrite a partially received answer.
          return;
        }
        if (response.statusCode == 409) {
          final error = jsonDecode(await response.stream
              .bytesToString()
              .timeout(const Duration(seconds: 15)));
          if (error['code'] == 'TURN_IN_PROGRESS') return;
        }
        final message = switch (response.statusCode) {
          404 => '삭제되었거나 사용할 수 없는 상담이에요. 새 상담을 시작해 주세요.',
          410 => '상담이 만료됐어요. 새 상담을 시작해 주세요.',
          409 => '이미 처리 중이거나 사용한 질문 번호예요.',
          401 => '다시 로그인해 주세요.',
          _ => '질문을 보내지 못했어요.',
        };
        yield _frame('delta', {'turn_id': turnId, 'text': message});
        return;
      }
      await for (final bytes
          in response.stream.timeout(const Duration(seconds: 65))) {
        yield bytes;
      }
    } finally {
      client.close();
    }
  }

  Stream<List<int>> _demoStream(
    String text,
    String turnId,
    CounselAnalysis? analysis,
    bool retry,
  ) async* {
    final deltas = demoReplyFor(text, analysis)?.deltas;
    if (deltas == null) {
      throw ArgumentError.value(text, 'text', '등록되지 않은 합성 입력');
    }

    for (final delta in deltas) {
      await Future<void>.delayed(const Duration(milliseconds: 350));
      yield _frame('delta', {'turn_id': turnId, 'text': delta});
    }

    await Future<void>.delayed(const Duration(milliseconds: 350));
    if (retry && text == demoInterruptedOpening) {
      yield _frame('delta', {'turn_id': turnId, 'text': '두 분의 중간 지점을 골라 보세요.'});
    }
    if (retry || text != demoInterruptedOpening) {
      yield _frame('done', {'turn_id': turnId, 'hints': []});
    }
  }

  List<int> _frame(String event, Map<String, Object> data) {
    return utf8.encode('event: $event\ndata: ${jsonEncode(data)}\n\n');
  }
}

Stream<CounselTurnUpdate> readCounselTurn(
  Stream<List<int>> source, {
  required String turnId,
}) async* {
  final text = StringBuffer();
  final data = <String>[];
  var event = '';

  try {
    await for (final line
        in source.transform(utf8.decoder).transform(const LineSplitter())) {
      if (line.isNotEmpty) {
        final colon = line.indexOf(':');
        final field = colon == -1 ? line : line.substring(0, colon);
        final rawValue = colon == -1 ? '' : line.substring(colon + 1);
        final value =
            rawValue.startsWith(' ') ? rawValue.substring(1) : rawValue;
        if (field == 'event') event = value;
        if (field == 'data') data.add(value);
        continue;
      }

      // The contract defines error as terminal without specifying a payload.
      if (event == 'error') {
        yield (
          text: text.toString(),
          status: CounselTurnStatus.incomplete,
          hints: noHints
        );
        return;
      }
      if (event == 'delta' || event == 'done') {
        final payload = jsonDecode(data.join('\n'));
        if (payload is! Map<String, dynamic>) break;
        if (payload['turn_id'] == turnId) {
          if (event == 'done') {
            if (payload['hints'] is! List) break;
            yield (
              text: text.toString(),
              status: CounselTurnStatus.complete,
              hints: _parseHints(payload['hints'] as List)
            );
            return;
          }
          final delta = payload['text'];
          if (delta is! String) break;
          text.write(delta);
          yield (
            text: text.toString(),
            status: CounselTurnStatus.streaming,
            hints: noHints
          );
        }
      }
      event = '';
      data.clear();
    }
  } on Object {
    // A transport or decoding failure before done leaves the received text visible.
  }

  yield (
    text: text.toString(),
    status: CounselTurnStatus.incomplete,
    hints: noHints
  );
}
