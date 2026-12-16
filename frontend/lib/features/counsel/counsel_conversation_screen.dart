import 'dart:async';

import 'package:flutter/material.dart';

import 'counsel_client.dart';
import 'counsel_persona.dart';
import 'counsel_style.dart';

class CounselConversationScreen extends StatefulWidget {
  const CounselConversationScreen({
    super.key,
    required this.client,
    required this.session,
  });

  final CounselClient client;
  final CounselSession session;

  @override
  State<CounselConversationScreen> createState() =>
      _CounselConversationScreenState();
}

class _CounselConversationScreenState extends State<CounselConversationScreen> {
  final _turns = <({String prompt, CounselTurnUpdate reply})>[];
  final _scroll = ScrollController();
  StreamSubscription<CounselTurnUpdate>? _subscription;
  int _nextTurn = 0;

  void _send(String prompt) {
    final index = _turns.length;
    final turnId = '${widget.session.id}-${++_nextTurn}';
    setState(() {
      _turns.add((
        prompt: prompt,
        reply: (text: '', status: CounselTurnStatus.streaming),
      ));
    });
    _showLatest();

    _subscription = widget.client.sendTurn(text: prompt, turnId: turnId).listen(
      (reply) {
        if (!mounted) return;
        final nearEnd = _scroll.hasClients && _scroll.position.extentAfter < 24;
        setState(() => _turns[index] = (prompt: prompt, reply: reply));
        if (nearEnd) _showLatest();
      },
    );
  }

  void _showLatest() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && _scroll.hasClients) {
        _scroll.jumpTo(_scroll.position.maxScrollExtent);
      }
    });
  }

  @override
  void dispose() {
    _subscription?.cancel();
    _scroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final lastTurn = _turns.isEmpty ? null : _turns.last;
    final persona = widget.session.persona;
    return Scaffold(
      backgroundColor: Colors.white,
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 620),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _ConversationHeader(persona: persona),
                Expanded(
                  child: ListView.separated(
                    controller: _scroll,
                    padding: const EdgeInsets.fromLTRB(18, 14, 18, 20),
                    itemCount: _turns.length,
                    separatorBuilder: (context, index) =>
                        const SizedBox(height: 22),
                    itemBuilder: (context, index) {
                      final turn = _turns[index];
                      return _TurnMessages(
                        persona: persona,
                        prompt: turn.prompt,
                        reply: turn.reply,
                      );
                    },
                  ),
                ),
                _ConversationComposer(
                  lastPrompt: lastTurn?.prompt,
                  status: lastTurn?.reply.status,
                  onSend: _send,
                  onReset: () => setState(_turns.clear),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _ConversationHeader extends StatelessWidget {
  const _ConversationHeader({required this.persona});

  final CounselPersona persona;

  @override
  Widget build(BuildContext context) {
    return CounselHeaderSurface(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 10, 18, 10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                const BackButton(color: counselInk),
                Expanded(
                  child: Wrap(
                    alignment: WrapAlignment.center,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    spacing: 8,
                    runSpacing: 4,
                    children: [
                      Text(
                        persona.displayName,
                        style: const TextStyle(
                          color: counselInk,
                          fontSize: 20,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                      const DecoratedBox(
                        decoration: BoxDecoration(
                          color: Colors.white,
                          borderRadius: BorderRadius.all(Radius.circular(30)),
                        ),
                        child: Padding(
                          padding: EdgeInsets.symmetric(
                            horizontal: 10,
                            vertical: 5,
                          ),
                          child: Text(
                            'AI 상담',
                            style: TextStyle(
                              color: counselAccent,
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                Image.asset(
                  persona.portraitAsset,
                  width: 58,
                  height: 48,
                  excludeFromSemantics: true,
                ),
              ],
            ),
            const SizedBox(height: 10),
            DecoratedBox(
              decoration: BoxDecoration(
                color: const Color(0xFFFFF6F8),
                borderRadius: BorderRadius.circular(14),
              ),
              child: const Padding(
                padding: EdgeInsets.symmetric(horizontal: 12, vertical: 9),
                child: Wrap(
                  alignment: WrapAlignment.center,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  spacing: 6,
                  children: [
                    Icon(Icons.link_off, size: 17, color: counselMuted),
                    Text(
                      '판독 요약 없이 상담 중',
                      style: TextStyle(
                        color: counselMuted,
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ConversationComposer extends StatelessWidget {
  const _ConversationComposer({
    required this.lastPrompt,
    required this.status,
    required this.onSend,
    required this.onReset,
  });

  final String? lastPrompt;
  final CounselTurnStatus? status;
  final ValueChanged<String> onSend;
  final VoidCallback onReset;

  @override
  Widget build(BuildContext context) {
    final waitingForAnswer =
        lastPrompt == demoOpening && status == CounselTurnStatus.complete;
    final canSend = lastPrompt == null || waitingForAnswer;
    final streaming = status == CounselTurnStatus.streaming;
    final (label, action) = switch ((streaming, waitingForAnswer, lastPrompt)) {
      (true, _, _) => ('상담사가 답변하고 있어요', null),
      (_, true, _) => ('답변 보내기 · $demoAnswer', () => onSend(demoAnswer)),
      (_, _, null) => ('정상 흐름 시작', () => onSend(demoOpening)),
      _ => ('시연 선택으로 돌아가기', onReset),
    };

    return DecoratedBox(
      decoration: const BoxDecoration(
        border: Border(top: BorderSide(color: counselDivider)),
      ),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(18, 8, 18, 12),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (lastPrompt == null)
              Align(
                alignment: Alignment.centerRight,
                child: TextButton(
                  onPressed: () => onSend(demoInterruptedOpening),
                  child: const Text('스트림 중단 시연'),
                ),
              ),
            Material(
              color: const Color(0xFFF7F3F5),
              borderRadius: BorderRadius.circular(30),
              clipBehavior: Clip.antiAlias,
              child: InkWell(
                onTap: action,
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 4, 5, 4),
                  child: Row(
                    children: [
                      Expanded(
                        child: Text(
                          label,
                          style: const TextStyle(
                            color: counselMuted,
                            fontSize: 14,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      DecoratedBox(
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: streaming ? counselDivider : counselAccent,
                        ),
                        child: Padding(
                          padding: const EdgeInsets.all(11),
                          child: Icon(
                            canSend || streaming
                                ? Icons.arrow_upward_rounded
                                : Icons.replay_rounded,
                            color: streaming ? counselMuted : Colors.white,
                            size: 24,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _TurnMessages extends StatelessWidget {
  const _TurnMessages({
    required this.persona,
    required this.prompt,
    required this.reply,
  });

  final CounselPersona persona;
  final String prompt;
  final CounselTurnUpdate reply;

  @override
  Widget build(BuildContext context) {
    final status = switch (reply.status) {
      CounselTurnStatus.streaming => '응답 수신 중',
      CounselTurnStatus.complete => '완료',
      CounselTurnStatus.incomplete => '미완료',
    };
    final replyColor = persona == CounselPersona.mongle
        ? const Color(0xFFF5EEFB)
        : counselPink;
    return LayoutBuilder(
      builder: (context, constraints) => Column(
        children: [
          Align(
            alignment: Alignment.centerRight,
            child: ConstrainedBox(
              constraints: BoxConstraints(
                maxWidth: constraints.maxWidth * 0.83,
              ),
              child: DecoratedBox(
                decoration: const BoxDecoration(
                  color: counselAccent,
                  borderRadius: BorderRadius.only(
                    topLeft: Radius.circular(20),
                    topRight: Radius.circular(6),
                    bottomLeft: Radius.circular(20),
                    bottomRight: Radius.circular(20),
                  ),
                ),
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 15,
                    vertical: 11,
                  ),
                  child: Text(
                    prompt,
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 15,
                      height: 1.55,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ),
            ),
          ),
          const SizedBox(height: 14),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              DecoratedBox(
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: replyColor,
                ),
                child: Image.asset(
                  persona.portraitAsset,
                  width: 44,
                  height: 44,
                  excludeFromSemantics: true,
                ),
              ),
              const SizedBox(width: 8),
              Flexible(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      persona.displayName,
                      style: const TextStyle(
                        color: counselInk,
                        fontSize: 14,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                    const SizedBox(height: 5),
                    DecoratedBox(
                      decoration: BoxDecoration(
                        color: replyColor,
                        borderRadius: const BorderRadius.only(
                          topLeft: Radius.circular(6),
                          topRight: Radius.circular(20),
                          bottomLeft: Radius.circular(20),
                          bottomRight: Radius.circular(20),
                        ),
                      ),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 14,
                          vertical: 10,
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            if (reply.text.isNotEmpty) ...[
                              Text(
                                reply.text,
                                style: const TextStyle(
                                  color: counselInk,
                                  fontSize: 15,
                                  height: 1.6,
                                ),
                              ),
                              const SizedBox(height: 4),
                            ],
                            Semantics(
                              liveRegion: true,
                              child: Text(
                                status,
                                style: TextStyle(
                                  color:
                                      reply.status ==
                                          CounselTurnStatus.incomplete
                                      ? counselAccent
                                      : counselMuted,
                                  fontSize: 12,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
