import 'dart:async';
import 'dart:math';

import 'analysis_models.dart';

/// 판독 화면에서 표시하는 자료 정보. sampleKey는 로컬 시연에서만 사용한다.
class AnalysisFile {
  const AnalysisFile({
    required this.name,
    required this.description,
    required this.isImage,
    required this.sampleKey,
  });

  final String name;
  final String description;
  final bool isImage;
  final String sampleKey; // 서버 app/analysis/samples 의 파일 이름
}

const analysisSampleFiles = [
  AnalysisFile(
    name: '성수 약속.txt',
    description: '카카오톡 대화 · 1 KB',
    isImage: false,
    sampleKey: 'promise_pc.txt',
  ),
  AnalysisFile(
    name: '주말 다툼.txt',
    description: '카카오톡 대화 · 1 KB',
    isImage: false,
    sampleKey: 'dispute_pc.txt',
  ),
  AnalysisFile(
    name: '성수 약속 캡처.png',
    description: '대화 캡처 · 28 KB',
    isImage: true,
    sampleKey: 'promise_capture.png',
  ),
  AnalysisFile(
    name: '흐린 캡처.png',
    description: '대화 캡처 · 읽기 어려운 예시',
    isImage: true,
    sampleKey: 'blurry.png',
  ),
];

/// POST /analyses 가 거절한 경우. code 는 서버 오류 code.
class AnalysisUploadError implements Exception {
  const AnalysisUploadError(this.code);

  final String code;
}

/// 없거나 삭제된 자료 (404).
class AnalysisNotFound implements Exception {
  const AnalysisNotFound();
}

/// 연결 실패 · 시간 초과. 같은 ID 로 다시 조회한다.
class AnalysisUnavailable implements Exception {
  const AnalysisUnavailable();
}

/// 상담 예시(counsel_demo.dart)가 성수 약속 텍스트 판독으로 알아보는 ID.
const promiseDemoAnalysisId = '71074d69-e394-4d93-8342-de108d2b5455';

typedef AnalysisTicket = ({String id, AnalysisStatus status});

abstract interface class AnalysisResults {
  Future<AnalysisView> fetch(String id);
  Future<void> delete(String id);
}

/// 서버 주소 없이 실행하는 로컬 판독 시연.
class AnalysisClient implements AnalysisResults {
  AnalysisClient({
    DemoAnalysisBackend? backend,
    this.latency = const Duration(milliseconds: 450),
  }) : _backend = backend ?? DemoAnalysisBackend();

  final DemoAnalysisBackend _backend;
  final Duration latency;

  Future<AnalysisTicket> submit(AnalysisKind kind, AnalysisFile file) async {
    await Future<void>.delayed(latency);
    final json = _backend.submit(kind.wire, file.sampleKey);
    return (
      id: json['id'] as String,
      status: AnalysisStatus.fromWire(json['status'] as String),
    );
  }

  Future<AnalysisView> fetch(String id) async {
    await Future<void>.delayed(latency);
    return AnalysisView.fromJson(_backend.fetch(id));
  }

  Future<void> delete(String id) async {
    await Future<void>.delayed(latency);
    _backend.delete(id);
  }
}

/// 서버 규칙 모델과 같은 결과를 내는 합성 서버.
/// 조회할 때마다 queued → processing → 결과 순서로 넘어간다.
class DemoAnalysisBackend {
  DemoAnalysisBackend({this.pollsUntilDone = 2});

  final int pollsUntilDone;
  final _jobs = <String, ({String kind, String sample})>{};
  final _polls = <String, int>{};
  final _random = Random();

  Map<String, Object?> submit(String kind, String sample) {
    if (!_knownSamples.contains(sample)) {
      throw const AnalysisUploadError('UNSUPPORTED_FILE');
    }
    final id = sample == 'promise_pc.txt' ? promiseDemoAnalysisId : _uuid();
    _jobs[id] = (kind: kind, sample: sample);
    _polls[id] = 0;
    return {'id': id, 'status': 'queued'};
  }

  Map<String, Object?> fetch(String id) {
    final job = _jobs[id];
    if (job == null) throw const AnalysisNotFound();
    final polls = _polls[id] = _polls[id]! + 1;
    if (polls <= pollsUntilDone) {
      return {'id': id, 'status': polls == 1 ? 'queued' : 'processing'};
    }
    final result = _demoResults['${job.sample}|${job.kind}'];
    if (result == null) {
      return {'id': id, 'status': 'failed', 'code': 'UNREADABLE_CAPTURE'};
    }
    return {'id': id, ...result};
  }

  void delete(String id) {
    if (_jobs.remove(id) == null) throw const AnalysisNotFound();
    _polls.remove(id);
  }

  String _uuid() {
    final hex = List.generate(32, (_) => _random.nextInt(16).toRadixString(16));
    hex[12] = '4';
    final s = hex.join();
    return '${s.substring(0, 8)}-${s.substring(8, 12)}-${s.substring(12, 16)}-'
        '${s.substring(16, 20)}-${s.substring(20)}';
  }
}

const _knownSamples = {
  'promise_pc.txt',
  'dispute_pc.txt',
  'promise_capture.png',
  'blurry.png',
};

const _promiseClues = [
  {'title': '구체적인 약속을 잡았어요', 'detail': '상대가 토요일 성수에서 보자고 했어요.'},
  {'title': '상대가 먼저 말을 걸었어요', 'detail': '대화 시작 1번 중 1번을 상대가 열었어요.'},
  {'title': '상대가 질문을 이어 갔어요', 'detail': '상대 메시지 2개 중 2개가 질문이었어요.'},
];

const _evenDispute = {
  'status': 'ready',
  'report': {
    'kind': 'dispute',
    'explanation': '서로 기대한 것이 엇갈렸어요',
    'shares': [50, 50],
    'clues': [
      {'title': '첫 번째 화자', 'detail': '뚜렷한 단서가 적었어요.', 'speaker': 0},
      {'title': '두 번째 화자', 'detail': '뚜렷한 단서가 적었어요.', 'speaker': 1},
    ],
  },
  'hints': [
    {'kind': 'gift', 'keyword': '화해 꽃다발'},
  ],
};

// backend 규칙 모델(ANALYSIS_AI_PROVIDER=rule) 출력 그대로. 바꾸면 tests/test_analysis_api.py 와 맞출 것.
const _demoResults = <String, Map<String, Object?>>{
  'promise_pc.txt|interest': {
    'status': 'ready',
    'report': {
      'kind': 'interest',
      'explanation': '상대가 먼저 약속을 제안했어요',
      'score': 75,
      'clues': _promiseClues,
    },
    'hints': [
      {'kind': 'place', 'keyword': '성수동 디저트'},
    ],
  },
  'promise_capture.png|interest': {
    'status': 'ready',
    'report': {
      'kind': 'interest',
      'explanation': '상대가 먼저 약속을 제안했어요',
      'score': 71,
      'clues': _promiseClues,
    },
    'hints': [
      {'kind': 'place', 'keyword': '성수동 디저트'},
    ],
  },
  'promise_pc.txt|dispute': _evenDispute,
  'promise_capture.png|dispute': _evenDispute,
  'dispute_pc.txt|interest': {
    'status': 'ready',
    'report': {
      'kind': 'interest',
      'explanation': '상대가 먼저 말을 걸었어요',
      'score': 66,
      'clues': [
        {'title': '상대가 먼저 말을 걸었어요', 'detail': '대화 시작 1번 중 1번을 상대가 열었어요.'},
        {'title': '상대가 질문을 이어 갔어요', 'detail': '상대 메시지 3개 중 1개가 질문이었어요.'},
        {'title': '답장이 빨랐어요', 'detail': '상대의 평균 답장 시간은 약 1분이에요.'},
      ],
    },
    'hints': [],
  },
  'dispute_pc.txt|dispute': {
    'status': 'ready',
    'report': {
      'kind': 'dispute',
      'explanation': '약속 시간을 서로 다르게 이해했어요',
      'shares': [57, 43],
      'clues': [
        {'title': '첫 번째 화자', 'detail': '날카로운 표현이 3번 나왔어요.', 'speaker': 0},
        {'title': '두 번째 화자', 'detail': '잘못을 인정한 말이 2번 있었어요.', 'speaker': 1},
      ],
    },
    'hints': [
      {'kind': 'gift', 'keyword': '화해 꽃다발'},
    ],
  },
};
