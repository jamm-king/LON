import 'dart:async';

import 'package:flutter/material.dart';

import '../discovery/discovery_client.dart';
import '../discovery/recommendation_cards.dart';
import 'counsel_client.dart';
import 'counsel_demo.dart'
    show counselExamples, demoReplyFor, demoSummaryPrompt;
import 'counsel_expression.dart';
import 'counsel_persona.dart';
import 'counsel_portrait.dart';
import 'counsel_style.dart';

class _Turn {
  _Turn(this.prompt, this.speaker, this.reply)
      : expression = CounselExpression.forReply(reply);

  final String prompt;
  final CounselCharacter speaker;
  final CounselTurnUpdate reply;
  final CounselExpression expression;
}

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
  final _turns = <_Turn>[];
  final _scroll = ScrollController();
  StreamSubscription<CounselTurnUpdate>? _subscription;
  int _nextTurn = 0;
  final _input = TextEditingController();

  void _send(String prompt, {bool retry = false}) {
    if (prompt.trim().isEmpty ||
        (_turns.isNotEmpty &&
            _turns.last.reply.status == CounselTurnStatus.streaming)) return;
    final demo = demoReplyFor(prompt, widget.session.analysis);
    if (!widget.client.connected && demo == null) return;
    if (!retry) _input.clear();
    final index = retry ? _turns.length - 1 : _turns.length;
    final persona = widget.session.persona;
    final speaker = persona == CounselPersona.luvAndNot
        ? (demo?.speaker ?? CounselCharacter.luv)
        : persona.characters.single;
    if (!retry) _nextTurn++;
    final turnId = '${widget.session.id}-$_nextTurn';
    final previous = retry ? _turns.last.reply.text : '';
    setState(() {
      final pending = _Turn(prompt, speaker, (
        text: previous,
        hints: noHints,
        status: CounselTurnStatus.streaming
      ));
      if (retry) {
        _turns[index] = pending;
      } else {
        _turns.add(pending);
      }
    });
    _showLatest();

    _subscription = widget.client
        .sendTurn(
            session: widget.session, text: prompt, turnId: turnId, retry: retry)
        .listen(
      (reply) {
        if (!mounted) return;
        final nearEnd = _scroll.hasClients && _scroll.position.extentAfter < 24;
        // SSE replay starts at byte zero. Keep the longer partial reply until
        // the new stream catches up, then replace the same bubble.
        final keepPartial = retry &&
            reply.status != CounselTurnStatus.complete &&
            previous.startsWith(reply.text);
        final update = keepPartial
            ? (text: previous, hints: noHints, status: reply.status)
            : reply;
        setState(() => _turns[index] = _Turn(prompt, speaker, update));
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
    _input.dispose();
    _scroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final lastTurn = _turns.isEmpty ? null : _turns.last;
    final persona = widget.session.persona;
    final linked = widget.session.analysis != null;
    return Scaffold(
      backgroundColor: Colors.white,
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 620),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _ConversationHeader(
                  persona: persona,
                  linked: linked,
                  expression: lastTurn?.expression ?? CounselExpression.neutral,
                ),
                Expanded(
                  child: _turns.isEmpty
                      ? widget.client.connected
                          ? Center(
                              child: linked
                                  ? OutlinedButton(
                                      onPressed: () => _send(demoSummaryPrompt),
                                      child: const Text(demoSummaryPrompt))
                                  : const Text('어떤 고민이 있으세요?'))
                          : _ExamplePrompts(onSend: _send, linked: linked)
                      : ListView.separated(
                          controller: _scroll,
                          padding: const EdgeInsets.fromLTRB(18, 14, 18, 20),
                          itemCount: _turns.length,
                          separatorBuilder: (context, index) =>
                              const SizedBox(height: 22),
                          itemBuilder: (context, index) => _TurnMessages(
                              _turns[index],
                              token: widget.client.token,
                              duo: widget.client.connected &&
                                  persona == CounselPersona.luvAndNot),
                        ),
                ),
                if (lastTurn?.reply.status == CounselTurnStatus.incomplete)
                  Center(
                    child: TextButton.icon(
                      onPressed: () => _send(lastTurn!.prompt, retry: true),
                      icon: const Icon(Icons.refresh),
                      label: const Text('답변 다시 받기'),
                    ),
                  )
                else if (widget.client.connected)
                  _ServerComposer(
                    controller: _input,
                    streaming:
                        lastTurn?.reply.status == CounselTurnStatus.streaming,
                    onSend: _send,
                  )
                else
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

class _ServerComposer extends StatelessWidget {
  const _ServerComposer({
    required this.controller,
    required this.streaming,
    required this.onSend,
  });

  final TextEditingController controller;
  final bool streaming;
  final ValueChanged<String> onSend;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: const BoxDecoration(
        border: Border(top: BorderSide(color: counselDivider)),
      ),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(18, 14, 18, 12),
        child: TextField(
          controller: controller,
          maxLength: 4000,
          maxLines: 3,
          minLines: 1,
          textInputAction: TextInputAction.send,
          onSubmitted: (text) => onSend(text.trim()),
          style: const TextStyle(fontSize: 15, color: counselInk),
          decoration: InputDecoration(
            hintText: '고민을 이야기해 주세요',
            hintStyle: const TextStyle(color: counselMuted, fontSize: 14),
            counterText: '',
            filled: true,
            fillColor: const Color(0xFFF8F5F7),
            contentPadding:
                const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(26),
              borderSide: BorderSide.none,
            ),
            suffixIcon: Padding(
              padding: const EdgeInsets.only(right: 2),
              child: IconButton(
                tooltip: '보내기',
                padding: const EdgeInsets.all(5),
                constraints:
                    const BoxConstraints.tightFor(width: 48, height: 48),
                onPressed:
                    streaming ? null : () => onSend(controller.text.trim()),
                icon: CircleAvatar(
                  radius: 19,
                  backgroundColor: streaming ? counselMuted : counselAccent,
                  child: const Icon(Icons.arrow_upward_rounded,
                      color: Colors.white),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _ConversationHeader extends StatelessWidget {
  const _ConversationHeader(
      {required this.persona, required this.expression, required this.linked});

  final CounselPersona persona;
  final CounselExpression expression;
  final bool linked;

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
                BackButton(
                  color: counselInk,
                  style: IconButton.styleFrom(
                    minimumSize: const Size.square(48),
                    visualDensity: VisualDensity.standard,
                  ),
                ),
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
                for (final character in persona.characters)
                  CounselPortrait(
                    character: character,
                    expression: expression,
                    size: persona == CounselPersona.luvAndNot ? 40 : 48,
                  ),
              ],
            ),
            const SizedBox(height: 10),
            DecoratedBox(
              decoration: BoxDecoration(
                color: const Color(0xFFFFF6F8),
                borderRadius: BorderRadius.circular(14),
              ),
              child: Padding(
                padding:
                    const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
                child: Wrap(
                  alignment: WrapAlignment.center,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  spacing: 6,
                  children: [
                    Icon(linked ? Icons.link : Icons.link_off,
                        size: 17, color: linked ? counselAccent : counselMuted),
                    Text(
                      linked ? '연결한 판독 요약 사용 중' : '판독 요약 없이 상담 중',
                      style: const TextStyle(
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

class _ExamplePrompts extends StatelessWidget {
  const _ExamplePrompts({required this.onSend, required this.linked});

  final ValueChanged<String> onSend;
  final bool linked;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(18, 14, 18, 20),
      children: [
        const Text(
          '상담 예시',
          style: TextStyle(
            color: counselInk,
            fontWeight: FontWeight.w800,
            fontSize: 18,
          ),
        ),
        const SizedBox(height: 4),
        const Text(
          '상황을 고르면 준비된 답변과 상담사의 표정을 볼 수 있어요.',
          style: TextStyle(color: counselMuted, fontSize: 14, height: 1.5),
        ),
        const SizedBox(height: 10),
        for (final prompt in [
          if (linked) demoSummaryPrompt,
          ...counselExamples.keys
        ])
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 3),
            child: OutlinedButton(
              onPressed: () => onSend(prompt),
              style: OutlinedButton.styleFrom(
                backgroundColor:
                    prompt == demoSummaryPrompt ? counselPink : null,
                foregroundColor: counselInk,
                side: const BorderSide(color: counselDivider),
                shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(16)),
                padding:
                    const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                minimumSize: const Size(48, 48),
                visualDensity: VisualDensity.standard,
              ),
              child: Row(
                children: [
                  Expanded(child: Text(prompt)),
                  const SizedBox(width: 6),
                  const Icon(Icons.chevron_right_rounded, color: counselAccent),
                ],
              ),
            ),
          ),
      ],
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
                  style: TextButton.styleFrom(
                    minimumSize: const Size.square(48),
                    visualDensity: VisualDensity.standard,
                  ),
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
  const _TurnMessages(this.turn, {required this.duo, required this.token});

  final bool duo;

  final _Turn turn;
  final String? token;

  @override
  Widget build(BuildContext context) {
    final reply = turn.reply;
    // The duo model returns an empathy paragraph followed by practical advice.
    final split = duo && turn.speaker == CounselCharacter.luv
        ? reply.text.indexOf('\n\n')
        : -1;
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
                    turn.prompt,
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
          const SizedBox(height: 18),
          if (split < 0)
            _ReplyBubble(turn.speaker, reply)
          else ...[
            _ReplyBubble(
                CounselCharacter.luv,
                (
                  hints: noHints,
                  text: reply.text.substring(0, split),
                  status: CounselTurnStatus.complete,
                ),
                showStatus: false),
            const SizedBox(height: 18),
            _ReplyBubble(CounselCharacter.not, (
              hints: noHints,
              text: reply.text.substring(split + 2),
              status: reply.status,
            )),
          ],
          if (reply.status == CounselTurnStatus.complete &&
              reply.hints.isNotEmpty) ...[
            const SizedBox(height: 16),
            RecommendationCards(
              hints: reply.hints,
              client: DiscoveryClient(token: token),
            ),
          ],
        ],
      ),
    );
  }
}

class _ReplyBubble extends StatelessWidget {
  const _ReplyBubble(this.speaker, this.reply, {this.showStatus = true});

  final CounselCharacter speaker;
  final CounselTurnUpdate reply;
  final bool showStatus;

  @override
  Widget build(BuildContext context) {
    final expression = CounselExpression.forReply(reply);
    final status = switch (reply.status) {
      CounselTurnStatus.streaming => '응답 수신 중',
      CounselTurnStatus.complete => '완료',
      CounselTurnStatus.incomplete => '미완료',
    };
    final replyColor = switch (speaker) {
      CounselCharacter.mongle ||
      CounselCharacter.not =>
        const Color(0xFFF5EEFB),
      CounselCharacter.ppiyagi || CounselCharacter.luv => counselPink,
    };
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        DecoratedBox(
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: replyColor,
          ),
          child: CounselPortrait(
            character: speaker,
            expression: expression,
            size: 43,
          ),
        ),
        const SizedBox(width: 8),
        Flexible(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                speaker.displayName,
                semanticsLabel:
                    '${speaker.displayName}, ${expression.label} 표정',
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
                        if (showStatus) const SizedBox(height: 4),
                      ],
                      if (showStatus)
                        Semantics(
                          liveRegion: true,
                          child: Text(
                            status,
                            style: TextStyle(
                              color:
                                  reply.status == CounselTurnStatus.incomplete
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
    );
  }
}
