import '../discovery/discovery_client.dart';

/// 판독 유형. 서버 값은 interest · dispute (docs/contracts.md).
enum AnalysisKind {
  interest('interest', '호감도'),
  dispute('dispute', '다툼');

  const AnalysisKind(this.wire, this.label);

  final String wire;
  final String label;

  static AnalysisKind fromWire(String value) =>
      values.firstWhere((kind) => kind.wire == value,
          orElse: () => throw FormatException('unknown kind', value));
}

/// 앱에 보이는 처리 단계. 서버의 deleting 은 404 로만 보인다.
enum AnalysisStatus {
  queued,
  processing,
  ready,
  failed;

  static AnalysisStatus fromWire(String value) =>
      values.firstWhere((status) => status.name == value,
          orElse: () => throw FormatException('unknown status', value));
}

class AnalysisClue {
  const AnalysisClue({required this.title, required this.detail, this.speaker});

  factory AnalysisClue.fromJson(Map<String, dynamic> json) => AnalysisClue(
        title: json['title'] as String,
        detail: json['detail'] as String,
        speaker: json['speaker'] as int?,
      );

  final String title;
  final String detail;
  final int? speaker; // 다툼만: 0 첫 번째 화자, 1 두 번째 화자
}

class AnalysisReport {
  const AnalysisReport({
    required this.kind,
    required this.explanation,
    required this.clues,
    this.score,
    this.shares,
  });

  /// 비율 합이 100 이 아니면 결과를 확정하지 않는다 (T03).
  factory AnalysisReport.fromJson(Map<String, dynamic> json) {
    final kind = AnalysisKind.fromWire(json['kind'] as String);
    final score = json['score'] as int?;
    final rawShares = json['shares'] as List?;
    final shares = rawShares?.map((v) => v as int).toList();
    if (kind == AnalysisKind.interest) {
      if (score == null || score < 0 || score > 100) {
        throw FormatException('interest needs score 0..100', json);
      }
    } else if (shares == null ||
        shares.length != 2 ||
        shares.any((v) => v < 0 || v > 100) ||
        shares[0] + shares[1] != 100) {
      throw FormatException('dispute needs two shares summing to 100', json);
    }
    return AnalysisReport(
      kind: kind,
      explanation: json['explanation'] as String,
      score: kind == AnalysisKind.interest ? score : null,
      shares: kind == AnalysisKind.dispute ? shares : null,
      clues: [
        for (final clue in (json['clues'] as List? ?? const []))
          AnalysisClue.fromJson(clue as Map<String, dynamic>),
      ],
    );
  }

  final AnalysisKind kind;
  final String explanation;
  final int? score;
  final List<int>? shares;
  final List<AnalysisClue> clues;
}

class AnalysisView {
  const AnalysisView({
    required this.id,
    required this.status,
    this.report,
    this.hints = const [],
    this.code,
  });

  factory AnalysisView.fromJson(Map<String, dynamic> json) {
    final status = AnalysisStatus.fromWire(json['status'] as String);
    return AnalysisView(
      id: json['id'] as String,
      status: status,
      report: status == AnalysisStatus.ready
          ? AnalysisReport.fromJson(json['report'] as Map<String, dynamic>)
          : null,
      hints: [
        for (final hint in (json['hints'] as List? ?? const []))
          (
            kind: (hint as Map<String, dynamic>)['kind'] as String,
            keyword: hint['keyword'] as String,
          ),
      ],
      code: json['code'] as String?,
    );
  }

  final String id;
  final AnalysisStatus status;
  final AnalysisReport? report;
  final List<RecommendationHint> hints;
  final String? code;
}
