import 'dart:convert';
import 'dart:math';

import 'counsel_demo.dart';
import 'counsel_persona.dart';

export 'counsel_demo.dart' show demoOpening, demoAnswer, demoInterruptedOpening;

enum CounselTurnStatus { streaming, complete, incomplete }

typedef CounselTurnUpdate = ({String text, CounselTurnStatus status});

typedef CounselSession = ({
  String id,
  CounselPersona persona,
  CounselAnalysis? analysis,
});

class CounselAnalysisUnavailable implements Exception {
  const CounselAnalysisUnavailable();
}

class CounselClient {
  const CounselClient();

  Future<CounselSession> createSession(
    CounselPersona persona, {
    String? analysisId,
  }) async {
    // The app uses local sessions until it can supply a shared auth token.
    if (analysisId != null && analysisId != demoAnalysis.analysisId) {
      throw const CounselAnalysisUnavailable();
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
  }) {
    return readCounselTurn(
      _demoStream(text, turnId, session.analysis),
      turnId: turnId,
    );
  }

  Stream<List<int>> _demoStream(
    String text,
    String turnId,
    CounselAnalysis? analysis,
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
    if (text != demoInterruptedOpening) {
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
      if (event == 'error') break;
      if (event == 'delta' || event == 'done') {
        final payload = jsonDecode(data.join('\n'));
        if (payload is! Map<String, dynamic>) break;
        if (payload['turn_id'] == turnId) {
          if (event == 'done') {
            if (payload['hints'] is! List) break;
            yield (text: text.toString(), status: CounselTurnStatus.complete);
            return;
          }
          final delta = payload['text'];
          if (delta is! String) break;
          text.write(delta);
          yield (text: text.toString(), status: CounselTurnStatus.streaming);
        }
      }
      event = '';
      data.clear();
    }
  } on Object {
    // A transport or decoding failure before done leaves the received text visible.
  }

  yield (text: text.toString(), status: CounselTurnStatus.incomplete);
}
