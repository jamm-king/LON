import 'package:flutter/material.dart';

import 'counsel_client.dart';
import 'counsel_conversation_screen.dart';
import 'counsel_demo.dart' show demoAnalysis;
import 'counsel_persona.dart';
import 'counsel_style.dart';

class CounselScreen extends StatefulWidget {
  const CounselScreen(
      {super.key, this.client = const CounselClient(), this.analysisId});

  final CounselClient client;
  final String? analysisId;

  @override
  State<CounselScreen> createState() => _CounselScreenState();
}

class _CounselScreenState extends State<CounselScreen> {
  CounselPersona _selected = CounselPersona.luvAndNot;
  late String? _analysisId = widget.analysisId;
  bool _starting = false;
  String? _startError;

  @override
  void didUpdateWidget(CounselScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.analysisId != oldWidget.analysisId) {
      _analysisId = widget.analysisId;
      _startError = null;
    }
  }

  Future<void> _toggleAnalysis() async {
    final linking = _analysisId == null;
    if (linking) {
      final accepted = await showModalBottomSheet<bool>(
        context: context,
        isScrollControlled: true,
        useSafeArea: true,
        backgroundColor: Colors.white,
        builder: (_) => const _SummaryPreview(),
      );
      if (!mounted || accepted != true || _analysisId != null) return;
    }
    setState(() {
      _analysisId = linking ? demoAnalysis.analysisId : null;
      _startError = null;
    });
  }

  void _select(CounselPersona persona) {
    if (_selected == persona) return;
    setState(() => _selected = persona);
  }

  Future<void> _start() async {
    if (_starting) return;
    setState(() {
      _starting = true;
      _startError = null;
    });

    try {
      final analysisId = _analysisId;
      var client = widget.client;
      if (CounselClient.api.isNotEmpty && !client.connected) {
        final signedIn = await signInForSession(context);
        if (!mounted || signedIn == null) return;
        client = signedIn;
      }
      final session =
          await client.createSession(_selected, analysisId: analysisId);
      if (!mounted || _analysisId != analysisId) return;
      await Navigator.of(context).push<void>(
        MaterialPageRoute(
          builder: (context) => CounselConversationScreen(
            client: client,
            session: session,
          ),
        ),
      );
    } on CounselAnalysisUnavailable catch (error) {
      _startError = switch (error.code) {
        'ANALYSIS_NOT_READY' => '판독이 완료된 후 다시 시도해 주세요.',
        'ANALYSIS_NOT_FOUND' => '판독을 찾을 수 없어요. 연결을 해제해 주세요.',
        'UNAUTHENTICATED' => '로그인이 만료됐어요. 다시 로그인해 주세요.',
        _ => '판독 요약을 불러오지 못했어요. 다시 시도해 주세요.',
      };
    } on Exception {
      _startError = '상담을 시작하지 못했어요. 로그인 정보를 확인해 주세요.';
    } finally {
      if (mounted) setState(() => _starting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final linked = _analysisId != null;
    final unavailable = !widget.client.connected &&
        CounselClient.api.isEmpty &&
        linked &&
        _analysisId != demoAnalysis.analysisId;
    final (icon, status) = switch (_analysisId) {
      null => (Icons.link_off, '연결된 판독 요약 없음'),
      _ when unavailable => (Icons.info_outline, '이 판독 요약을 불러올 수 없어요.'),
      _ => (Icons.link, '판독 요약 1건 연결됨'),
    };
    return Scaffold(
      backgroundColor: Colors.white,
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 620),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 16),
              children: [
                if (Navigator.canPop(context))
                  const Align(
                      alignment: Alignment.centerLeft, child: BackButton()),
                _PersonaIntro(persona: _selected),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 10),
                  child: Column(
                    children: [
                      for (final persona in CounselPersona.values)
                        _PersonaOption(
                          persona: persona,
                          selected: persona == _selected,
                          onTap: _starting ? null : () => _select(persona),
                        ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
      bottomNavigationBar: SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 12),
          child: Center(
            heightFactor: 1,
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 580),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Padding(
                    padding: const EdgeInsets.only(left: 4, bottom: 6),
                    child: Row(
                      children: [
                        Icon(icon,
                            color: linked ? counselAccent : counselMuted,
                            size: 18),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Semantics(
                            liveRegion: true,
                            child: Text(status,
                                style: const TextStyle(
                                    color: counselMuted, fontSize: 14)),
                          ),
                        ),
                        TextButton(
                          onPressed: _starting ? null : _toggleAnalysis,
                          style: TextButton.styleFrom(
                            foregroundColor: counselAccent,
                            minimumSize: const Size.square(48),
                            visualDensity: VisualDensity.standard,
                          ),
                          child: Text(linked ? '연결 해제' : '예시 연결'),
                        ),
                      ],
                    ),
                  ),
                  if (_startError != null)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Semantics(
                        liveRegion: true,
                        child: Text(
                          _startError!,
                          style: TextStyle(color: theme.colorScheme.error),
                        ),
                      ),
                    ),
                  FilledButton(
                    style: FilledButton.styleFrom(
                      minimumSize: const Size(0, 54),
                      visualDensity: VisualDensity.standard,
                      padding: const EdgeInsets.symmetric(
                        horizontal: 20,
                        vertical: 12,
                      ),
                      backgroundColor: counselAccent,
                      foregroundColor: Colors.white,
                      textStyle: theme.textTheme.labelLarge?.copyWith(
                        fontSize: 16,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    onPressed: _starting || unavailable ? null : _start,
                    child: Text(
                      _starting
                          ? '상담을 여는 중…'
                          : '${_selected.displayName}${_selected == CounselPersona.luvAndNot ? '과' : '와'} 상담 시작하기',
                      textAlign: TextAlign.center,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _SummaryPreview extends StatelessWidget {
  const _SummaryPreview();

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      top: false,
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(22, 24, 22, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text(
              '성수 약속 · 판독 예시',
              style: TextStyle(
                  color: counselInk, fontSize: 20, fontWeight: FontWeight.w800),
            ),
            const SizedBox(height: 12),
            Text(
              demoAnalysis.summary,
              style:
                  const TextStyle(color: counselInk, fontSize: 15, height: 1.6),
            ),
            const SizedBox(height: 12),
            const Text(
              '예시 대화에서 만든 요약이에요. 상담을 시작하기 전에 연결을 해제할 수 있어요.',
              style: TextStyle(color: counselMuted, fontSize: 14, height: 1.5),
            ),
            const SizedBox(height: 20),
            FilledButton(
              style: FilledButton.styleFrom(
                backgroundColor: counselAccent,
                minimumSize: const Size(48, 54),
                visualDensity: VisualDensity.standard,
              ),
              onPressed: () => Navigator.pop(context, true),
              child: const Text('이 요약 연결하기'),
            ),
            TextButton(
              style: TextButton.styleFrom(
                foregroundColor: counselMuted,
                minimumSize: const Size.square(48),
                visualDensity: VisualDensity.standard,
              ),
              onPressed: () => Navigator.pop(context, false),
              child: const Text('취소'),
            ),
          ],
        ),
      ),
    );
  }
}

class _PersonaIntro extends StatelessWidget {
  const _PersonaIntro({required this.persona});

  final CounselPersona persona;

  @override
  Widget build(BuildContext context) {
    final title = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          '오늘은 누구와 이야기할까요?',
          style: const TextStyle(
            color: counselInk,
            fontSize: 26,
            height: 1.23,
            fontWeight: FontWeight.w800,
            letterSpacing: -0.6,
          ),
        ),
        const SizedBox(height: 12),
        const Text(
          '지금 나에게 필요한 대화 방식을 골라 보세요.',
          style: TextStyle(color: counselMuted, fontSize: 14, height: 1.55),
        ),
      ],
    );
    final artwork = Image.asset(
      persona.cloudAsset,
      height: 174,
      fit: BoxFit.contain,
      gaplessPlayback: true,
      excludeFromSemantics: true,
    );

    return CounselHeaderSurface(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(24, 14, 16, 14),
        child: Column(
          children: [
            const Align(
              alignment: Alignment.centerLeft,
              child: Text.rich(
                TextSpan(
                  text: 'Luv ',
                  children: [
                    TextSpan(
                      text: 'Or',
                      style: TextStyle(
                        color: counselAccent,
                        fontStyle: FontStyle.italic,
                      ),
                    ),
                    TextSpan(text: ' Not'),
                  ],
                ),
                style: TextStyle(
                  color: counselInk,
                  fontSize: 25,
                  fontWeight: FontWeight.w900,
                  letterSpacing: -1.2,
                ),
              ),
            ),
            const SizedBox(height: 14),
            LayoutBuilder(
              builder: (context, constraints) {
                if (constraints.maxWidth < 265 ||
                    MediaQuery.textScalerOf(context).scale(16) >= 24) {
                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      title,
                      Center(child: artwork),
                    ],
                  );
                }
                return Row(
                  children: [
                    Expanded(child: title),
                    const SizedBox(width: 8),
                    Expanded(child: artwork),
                  ],
                );
              },
            ),
          ],
        ),
      ),
    );
  }
}

class _PersonaOption extends StatelessWidget {
  const _PersonaOption({
    required this.persona,
    required this.selected,
    required this.onTap,
  });

  final CounselPersona persona;
  final bool selected;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final shape = RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(22),
      side: BorderSide(
        color: selected ? counselAccent : Colors.transparent,
        width: 1.5,
      ),
    );
    final portraitBackground = switch (persona) {
      CounselPersona.ppiyagi => const Color(0xFFFFF5E5),
      CounselPersona.mongle => const Color(0xFFF5EEFB),
      CounselPersona.luvAndNot => Colors.transparent,
    };

    return Column(
      children: [
        Material(
          color: selected ? counselPink : Colors.white,
          shape: shape,
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            onTap: onTap,
            child: Semantics(
              selected: selected,
              child: Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: 12,
                  vertical: 12,
                ),
                child: Row(
                  children: [
                    SizedBox.square(
                      dimension: 84,
                      child: DecoratedBox(
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: portraitBackground,
                        ),
                        child: Image.asset(
                          persona.portraitAsset,
                          excludeFromSemantics: true,
                        ),
                      ),
                    ),
                    const SizedBox(width: 16),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Wrap(
                            spacing: 8,
                            runSpacing: 2,
                            crossAxisAlignment: WrapCrossAlignment.center,
                            children: [
                              Text(
                                persona.displayName,
                                style: const TextStyle(
                                  color: counselInk,
                                  fontSize: 19,
                                  fontWeight: FontWeight.w800,
                                ),
                              ),
                              Text(
                                persona.style,
                                style: TextStyle(
                                  color:
                                      selected ? counselAccent : counselMuted,
                                  fontSize: 13,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 5),
                          Text(
                            persona.description,
                            style: const TextStyle(
                              color: counselMuted,
                              fontSize: 14,
                              height: 1.45,
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 8),
                    Icon(
                      selected
                          ? Icons.check_circle
                          : Icons.radio_button_unchecked,
                      color: selected ? counselAccent : counselMuted,
                      size: 24,
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
        SizedBox(
          height: 5,
          child: selected
              ? null
              : const Divider(
                  height: 1,
                  indent: 14,
                  endIndent: 14,
                  color: counselDivider,
                ),
        ),
      ],
    );
  }
}

Future<CounselClient?> signInForSession(BuildContext context) async {
  final credentials = await showDialog<(String, String)>(
    context: context,
    builder: (_) => const _LoginDialog(),
  );
  if (credentials == null) return null;
  return CounselClient.login(credentials.$1, credentials.$2);
}

class _LoginDialog extends StatefulWidget {
  const _LoginDialog();

  @override
  State<_LoginDialog> createState() => _LoginDialogState();
}

class _LoginDialogState extends State<_LoginDialog> {
  String email = '';
  String password = '';

  @override
  Widget build(BuildContext context) => AlertDialog(
        title: const Text('로그인'),
        content: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(
              keyboardType: TextInputType.emailAddress,
              decoration: const InputDecoration(labelText: '이메일'),
              onChanged: (value) => email = value),
          TextField(
              obscureText: true,
              decoration: const InputDecoration(labelText: '비밀번호'),
              onChanged: (value) => password = value),
        ])),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context), child: const Text('취소')),
          FilledButton(
              onPressed: () => Navigator.pop(context, (email, password)),
              child: const Text('로그인')),
        ],
      );
}
