import 'dart:async';

import 'package:flutter/material.dart';

import 'analysis_client.dart';
import 'analysis_delete_sheet.dart';
import 'analysis_models.dart';
import 'analysis_result_screen.dart';
import 'analysis_screen.dart';
import 'analysis_style.dart';
import 'analysis_text.dart';

/// B2 판독 진행. ready 면 B3 로 바꾸고, failed 면 실패 안내.
class AnalysisProgressScreen extends StatefulWidget {
  const AnalysisProgressScreen({
    super.key,
    required this.client,
    required this.analysisId,
    required this.kind,
    required this.file,
    this.onStartCounsel,
    this.pollInterval = const Duration(seconds: 1),
  });

  final AnalysisResults client;
  final String analysisId;
  final AnalysisKind kind;
  final AnalysisFile file;
  final StartCounsel? onStartCounsel;
  final Duration pollInterval;

  @override
  State<AnalysisProgressScreen> createState() => _AnalysisProgressScreenState();
}

class _AnalysisProgressScreenState extends State<AnalysisProgressScreen> {
  AnalysisStatus _status = AnalysisStatus.queued;
  String? _failureCode;
  bool _offline = false;
  bool _deleting = false;
  Timer? _timer;
  bool _polling = false;

  @override
  void initState() {
    super.initState();
    _poll();
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  void _schedule() {
    _timer?.cancel();
    _timer = Timer(widget.pollInterval, _poll);
  }

  Future<void> _poll() async {
    if (_polling || _deleting || !mounted) return;
    _polling = true;
    try {
      final view = await widget.client.fetch(widget.analysisId);
      if (!mounted || _deleting) return;
      if (view.status == AnalysisStatus.ready) {
        await Navigator.of(context).pushReplacement<void, void>(
          MaterialPageRoute(
            builder: (context) => AnalysisResultScreen(
              client: widget.client,
              view: view,
              file: widget.file,
              onStartCounsel: widget.onStartCounsel,
            ),
          ),
        );
        return;
      }
      setState(() {
        _offline = false;
        _status = view.status;
        _failureCode = view.code;
      });
      if (view.status != AnalysisStatus.failed) _schedule();
    } on AnalysisNotFound {
      if (mounted) Navigator.of(context).pop();
    } on Object {
      // 조회 실패는 같은 ID 로 다시 조회한다 (screens.md B2).
      if (!mounted) return;
      setState(() => _offline = true);
      _schedule();
    } finally {
      _polling = false;
    }
  }

  Future<void> _delete() async {
    final ok = await confirmAnalysisDelete(context,
        file: widget.file, kind: widget.kind);
    if (!ok || !mounted) return;
    setState(() => _deleting = true);
    _timer?.cancel();
    try {
      await widget.client.delete(widget.analysisId);
    } on AnalysisNotFound {
      // 이미 지워졌으면 그대로 돌아간다.
    } on Object {
      if (!mounted) return;
      setState(() => _deleting = false);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('삭제하지 못했어요. 다시 시도해 주세요.')),
      );
      _schedule();
      return;
    }
    if (mounted) Navigator.of(context).popUntil((route) => route.isFirst);
  }

  @override
  Widget build(BuildContext context) {
    final failed = _status == AnalysisStatus.failed;
    return Scaffold(
      extendBodyBehindAppBar: true,
      backgroundColor: Colors.white,
      appBar: analysisAppBar(
        context,
        title: failed ? '판독 실패' : '${widget.kind.label} 판독',
        onDelete: _deleting ? null : _delete,
      ),
      body: AnalysisHeaderSurface(
        child: SafeArea(
          child: failed
              ? _FailureBody(code: _failureCode, file: widget.file)
              : _ProgressBody(
                  status: _status, file: widget.file, offline: _offline),
        ),
      ),
      bottomNavigationBar: failed
          ? AnalysisBottomBar(children: [
              AnalysisPrimaryButton(
                label: '다른 자료 선택하기',
                onPressed: () => Navigator.of(context).pop(),
              ),
            ])
          : null,
    );
  }
}

ProgressStep _activeStep(AnalysisStatus status) =>
    status == AnalysisStatus.queued
        ? ProgressStep.received
        : ProgressStep.analyzing;

class _ProgressBody extends StatelessWidget {
  const _ProgressBody(
      {required this.status, required this.file, required this.offline});

  final AnalysisStatus status;
  final AnalysisFile file;
  final bool offline;

  @override
  Widget build(BuildContext context) {
    final active = _activeStep(status);
    return AnalysisPage(
      children: [
        const SizedBox(height: 8),
        Image.asset(ppiyagiCloud,
            height: 230, fit: BoxFit.contain, excludeFromSemantics: true),
        const SizedBox(height: 18),
        Semantics(
          liveRegion: true,
          child: Text(
            status == AnalysisStatus.queued ? '파일을 받고 있어요' : '대화의 흐름을 살펴보고 있어요',
            textAlign: TextAlign.center,
            style: const TextStyle(
                color: analysisInk, fontSize: 26, fontWeight: FontWeight.w900),
          ),
        ),
        const SizedBox(height: 8),
        Text(file.name,
            textAlign: TextAlign.center,
            style: const TextStyle(color: analysisMuted, fontSize: 16)),
        const SizedBox(height: 28),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 12),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(26),
            border: Border.all(color: analysisDivider),
          ),
          child: Column(
            children: [
              for (final step in ProgressStep.values)
                _StepRow(step: step, active: active),
            ],
          ),
        ),
        const SizedBox(height: 40),
        Semantics(
          liveRegion: offline,
          child: Text(
            offline ? '연결이 불안정해요. 다시 확인하고 있어요.' : '판독이 끝나면 결과가 바로 열려요.',
            textAlign: TextAlign.center,
            style: const TextStyle(color: analysisMuted, fontSize: 15),
          ),
        ),
      ],
    );
  }
}

class _StepRow extends StatelessWidget {
  const _StepRow({required this.step, required this.active});

  final ProgressStep step;
  final ProgressStep active;

  @override
  Widget build(BuildContext context) {
    final done = step.index < active.index;
    final current = step == active;
    final label = progressStepLabels[step]!;
    final state = done ? '완료' : (current ? '진행 중' : '대기');
    return Semantics(
      label: '$label $state',
      excludeSemantics: true,
      child: ConstrainedBox(
        constraints: const BoxConstraints(minHeight: 56),
        child: Row(
          children: [
            Icon(
              done
                  ? Icons.check_circle
                  : (current
                      ? Icons.manage_search
                      : Icons.radio_button_unchecked),
              color: done
                  ? const Color(0xFF5C4658)
                  : (current ? analysisAccent : analysisMuted),
              size: 28,
            ),
            const SizedBox(width: 16),
            Expanded(
              child: Text(
                label,
                style: TextStyle(
                  fontSize: 17,
                  fontWeight: FontWeight.w700,
                  color: current
                      ? analysisAccent
                      : (done ? analysisInk : analysisMuted),
                ),
              ),
            ),
            if (current)
              Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                decoration: BoxDecoration(
                    color: analysisPink,
                    borderRadius: BorderRadius.circular(20)),
                child: const Text(
                  '진행 중',
                  style: TextStyle(
                      color: analysisAccent, fontWeight: FontWeight.w700),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _FailureBody extends StatelessWidget {
  const _FailureBody({required this.code, required this.file});

  final String? code;
  final AnalysisFile file;

  @override
  Widget build(BuildContext context) {
    final copy = failureCopy(code);
    return AnalysisPage(
      children: [
        const SizedBox(height: 24),
        Image.asset(ppiyagiPortrait,
            height: 220, fit: BoxFit.contain, excludeFromSemantics: true),
        const SizedBox(height: 24),
        Semantics(
          liveRegion: true,
          child: Text(
            copy.title,
            textAlign: TextAlign.center,
            style: const TextStyle(
                color: analysisInk, fontSize: 26, fontWeight: FontWeight.w900),
          ),
        ),
        const SizedBox(height: 12),
        Text(
          copy.reason,
          textAlign: TextAlign.center,
          style:
              const TextStyle(color: analysisMuted, fontSize: 15, height: 1.6),
        ),
        const SizedBox(height: 32),
        Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
            color: const Color(0xFFFFF5F7),
            borderRadius: BorderRadius.circular(24),
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Icon(Icons.crop_free, color: analysisAccent),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      '이렇게 다시 올려 보세요',
                      style: TextStyle(
                          color: analysisInk,
                          fontSize: 17,
                          fontWeight: FontWeight.w800),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      copy.retry,
                      style: const TextStyle(
                          color: analysisMuted, fontSize: 14, height: 1.6),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 36),
        Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(
                file.isImage
                    ? Icons.image_outlined
                    : Icons.description_outlined,
                color: analysisMuted),
            const SizedBox(width: 8),
            Flexible(
                child: Text(file.name,
                    style:
                        const TextStyle(color: analysisMuted, fontSize: 16))),
          ],
        ),
      ],
    );
  }
}
