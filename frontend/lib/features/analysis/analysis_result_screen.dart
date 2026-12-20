import 'package:flutter/material.dart';

import '../discovery/discovery_client.dart';
import '../discovery/recommendation_cards.dart';
import 'analysis_client.dart';
import 'analysis_delete_sheet.dart';
import 'analysis_models.dart';
import 'analysis_screen.dart';
import 'analysis_style.dart';
import 'server_analysis_client.dart';

/// B3 판독 결과. AI 추정 표시 · 수치 · 근거 · 상담 연결 · 삭제.
class AnalysisResultScreen extends StatefulWidget {
  const AnalysisResultScreen({
    super.key,
    required this.client,
    required this.view,
    required this.file,
    this.onStartCounsel,
  });

  final AnalysisResults client;
  final AnalysisView view;
  final AnalysisFile file;
  final StartCounsel? onStartCounsel;

  @override
  State<AnalysisResultScreen> createState() => _AnalysisResultScreenState();
}

class _AnalysisResultScreenState extends State<AnalysisResultScreen> {
  bool _deleting = false;

  AnalysisReport get _report => widget.view.report!;

  Future<void> _delete() async {
    final ok = await confirmAnalysisDelete(context,
        file: widget.file, kind: _report.kind);
    if (!ok || !mounted) return;
    setState(() => _deleting = true);
    try {
      await widget.client.delete(widget.view.id);
    } on AnalysisNotFound {
      // 이미 지워졌다.
    } on Object {
      if (!mounted) return;
      setState(() => _deleting = false);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('삭제하지 못했어요. 다시 시도해 주세요.')),
      );
      return;
    }
    if (mounted) Navigator.of(context).popUntil((route) => route.isFirst);
  }

  void _counsel() {
    final start = widget.onStartCounsel;
    if (start != null) {
      start(context, widget.view.id);
      return;
    }
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('상담 연결은 상담 화면과 연동한 뒤 열려요.')),
    );
  }

  @override
  Widget build(BuildContext context) {
    final report = _report;
    final interest = report.kind == AnalysisKind.interest;
    return Scaffold(
      extendBodyBehindAppBar: true,
      backgroundColor: Colors.white,
      appBar: analysisAppBar(context,
          title: '판독 결과', onDelete: _deleting ? null : _delete),
      body: AnalysisHeaderSurface(
        child: SafeArea(
          child: AnalysisPage(
            children: [
              Row(
                children: [
                  Expanded(
                    child: Semantics(
                      header: true,
                      child: Text(
                        interest ? '상대의 호감도' : '다툼의 책임 비율',
                        style: const TextStyle(
                            color: analysisInk,
                            fontSize: 19,
                            fontWeight: FontWeight.w800),
                      ),
                    ),
                  ),
                  const _AiBadge(),
                ],
              ),
              const SizedBox(height: 18),
              if (interest)
                _InterestHeadline(report: report)
              else
                _DisputeHeadline(report: report),
              const SizedBox(height: 30),
              Semantics(
                header: true,
                child: Text(
                  interest ? '어떤 단서가 있었나요?' : '어디서 엇갈렸나요?',
                  style: const TextStyle(
                      color: analysisInk,
                      fontSize: 21,
                      fontWeight: FontWeight.w800),
                ),
              ),
              const SizedBox(height: 18),
              if (report.clues.isEmpty)
                const Text('뚜렷한 단서를 찾지 못했어요.',
                    style: TextStyle(color: analysisMuted, fontSize: 15))
              else
                for (final (index, clue) in report.clues.indexed)
                  _ClueRow(clue: clue, index: index, interest: interest),
              if (interest) ...[
                const Divider(height: 36, color: analysisDivider),
                const _Notice('대화에 나타난 단서로 추정한 점수예요.\n상대의 실제 마음과는 다를 수 있어요.'),
              ],
              if (widget.view.hints.isNotEmpty) ...[
                const SizedBox(height: 20),
                RecommendationCards(
                  hints: widget.view.hints,
                  // 서버 판독이면 같은 로그인으로 D 의 추천 API 를 부른다.
                  client: DiscoveryClient(
                      token: switch (widget.client) {
                    ServerAnalysisClient(:final token) => token,
                    _ => null,
                  }),
                ),
              ],
            ],
          ),
        ),
      ),
      bottomNavigationBar: AnalysisBottomBar(children: [
        AnalysisPrimaryButton(
            label: '이 내용으로 상담하기', onPressed: _deleting ? null : _counsel),
      ]),
    );
  }
}

class _AiBadge extends StatelessWidget {
  const _AiBadge();

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
      decoration: BoxDecoration(
          color: Colors.white.withValues(alpha: 0.85),
          borderRadius: BorderRadius.circular(22)),
      child: const Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.auto_awesome, color: analysisAccent, size: 18),
          SizedBox(width: 6),
          Text('AI 추정',
              style: TextStyle(
                  color: analysisAccent, fontWeight: FontWeight.w700)),
        ],
      ),
    );
  }
}

class _InterestHeadline extends StatelessWidget {
  const _InterestHeadline({required this.report});

  final AnalysisReport report;

  @override
  Widget build(BuildContext context) {
    final score = report.score!;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AnalysisArtRow(
          asset: ppiyagiPortrait,
          artWidth: 130,
          text: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Semantics(
                label: '호감도 100점 중 $score점',
                excludeSemantics: true,
                child: Text.rich(
                  TextSpan(
                    text: '$score',
                    style: const TextStyle(
                        fontSize: 72, fontWeight: FontWeight.w900, height: 1),
                    children: const [
                      TextSpan(
                          text: '점',
                          style: TextStyle(
                              fontSize: 26, fontWeight: FontWeight.w800)),
                    ],
                  ),
                  style: const TextStyle(color: analysisAccent),
                ),
              ),
              const SizedBox(height: 16),
              Text(
                report.explanation,
                style: const TextStyle(
                    color: analysisInk,
                    fontSize: 22,
                    height: 1.35,
                    fontWeight: FontWeight.w800),
              ),
            ],
          ),
        ),
        const SizedBox(height: 24),
        ClipRRect(
          borderRadius: BorderRadius.circular(8),
          child: LinearProgressIndicator(
            value: score / 100,
            minHeight: 16,
            backgroundColor: const Color(0xFFF5E6EC),
            color: analysisAccent,
            semanticsLabel: '호감도',
          ),
        ),
        const SizedBox(height: 8),
        const Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text('0점', style: TextStyle(color: analysisMuted)),
            Text('100점', style: TextStyle(color: analysisMuted)),
          ],
        ),
      ],
    );
  }
}

class _DisputeHeadline extends StatelessWidget {
  const _DisputeHeadline({required this.report});

  final AnalysisReport report;

  @override
  Widget build(BuildContext context) {
    final shares = report.shares!;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AnalysisArtRow(
          asset: luvAndNotPortrait,
          artWidth: 130,
          artHeight: 150,
          text: Text(
            report.explanation,
            style: const TextStyle(
                color: analysisInk,
                fontSize: 24,
                height: 1.35,
                fontWeight: FontWeight.w800),
          ),
        ),
        const SizedBox(height: 24),
        Semantics(
          label: '첫 번째 화자 ${shares[0]}퍼센트, 두 번째 화자 ${shares[1]}퍼센트',
          excludeSemantics: true,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Wrap(
                alignment: WrapAlignment.spaceBetween,
                runSpacing: 6,
                children: [
                  _ShareLabel(
                      label: '첫 번째 화자',
                      value: shares[0],
                      color: analysisAccent),
                  _ShareLabel(
                      label: '두 번째 화자',
                      value: shares[1],
                      color: analysisPurple),
                ],
              ),
              const SizedBox(height: 14),
              ClipRRect(
                borderRadius: BorderRadius.circular(8),
                child: SizedBox(
                  height: 16,
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (shares[0] > 0)
                        Expanded(
                            flex: shares[0],
                            child: const ColoredBox(color: Color(0xFFEC5A86))),
                      if (shares[0] > 0 && shares[1] > 0)
                        const SizedBox(width: 4),
                      if (shares[1] > 0)
                        Expanded(
                            flex: shares[1],
                            child: const ColoredBox(color: Color(0xFFB79AD3))),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        const _Notice('AI가 대화 일부를 보고 추정한 비율이에요.\n누구의 잘못인지 단정할 수 없어요.'),
      ],
    );
  }
}

class _ShareLabel extends StatelessWidget {
  const _ShareLabel(
      {required this.label, required this.value, required this.color});

  final String label;
  final int value;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Text.rich(
      TextSpan(
        text: '$label  ',
        style: const TextStyle(
            color: analysisInk, fontSize: 17, fontWeight: FontWeight.w700),
        children: [
          TextSpan(
              text: '$value%',
              style: TextStyle(
                  color: color, fontSize: 28, fontWeight: FontWeight.w900)),
        ],
      ),
    );
  }
}

class _ClueRow extends StatelessWidget {
  const _ClueRow(
      {required this.clue, required this.index, required this.interest});

  final AnalysisClue clue;
  final int index;
  final bool interest;

  @override
  Widget build(BuildContext context) {
    final lavender = interest ? index.isOdd : clue.speaker == 1;
    final icon = interest
        ? (index == 0 ? Icons.event_note : Icons.forum_outlined)
        : (clue.speaker == 1 ? Icons.chat_bubble_outline : Icons.schedule);
    return Padding(
      padding: const EdgeInsets.only(bottom: 22),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: 52,
            height: 52,
            decoration: BoxDecoration(
                color: lavender ? analysisLavender : analysisPink,
                shape: BoxShape.circle),
            child:
                Icon(icon, color: lavender ? analysisPurple : analysisAccent),
          ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(clue.title,
                    style: const TextStyle(
                        color: analysisInk,
                        fontSize: 18,
                        fontWeight: FontWeight.w800)),
                const SizedBox(height: 6),
                Text(clue.detail,
                    style: const TextStyle(
                        color: analysisMuted, fontSize: 15, height: 1.55)),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _Notice extends StatelessWidget {
  const _Notice(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Icon(Icons.info_outline, color: analysisMuted, size: 20),
        const SizedBox(width: 10),
        Expanded(
            child: Text(text,
                style: const TextStyle(
                    color: analysisMuted, fontSize: 14, height: 1.55))),
      ],
    );
  }
}
