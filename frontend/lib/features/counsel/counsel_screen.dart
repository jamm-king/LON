import 'dart:async';

import 'package:flutter/material.dart';

import 'counsel_client.dart';

class CounselScreen extends StatefulWidget {
  const CounselScreen({super.key});

  @override
  State<CounselScreen> createState() => _CounselScreenState();
}

class _CounselScreenState extends State<CounselScreen> {
  final _client = const CounselClient();
  final _turns = <({String prompt, CounselTurnUpdate reply})>[];
  StreamSubscription<CounselTurnUpdate>? _subscription;
  int _nextTurn = 0;

  void _send(String prompt) {
    final index = _turns.length;
    final turnId = 'demo-${++_nextTurn}';
    setState(() {
      _turns.add((
        prompt: prompt,
        reply: (text: '', status: CounselTurnStatus.streaming),
      ));
    });

    _subscription = _client.sendTurn(text: prompt, turnId: turnId).listen((
      reply,
    ) {
      if (!mounted) return;
      setState(() => _turns[index] = (prompt: prompt, reply: reply));
    });
  }

  @override
  void dispose() {
    _subscription?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final lastTurn = _turns.isEmpty ? null : _turns.last;
    return Scaffold(
      appBar: AppBar(title: const Text('AI 상담')),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('합성 대화 시연', style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 12),
              Expanded(
                child: ListView.separated(
                  reverse: true,
                  itemCount: _turns.length,
                  separatorBuilder: (context, index) =>
                      const SizedBox(height: 16),
                  itemBuilder: (context, index) {
                    final turn = _turns[_turns.length - 1 - index];
                    return _TurnMessages(
                      prompt: turn.prompt,
                      reply: turn.reply,
                    );
                  },
                ),
              ),
              const SizedBox(height: 12),
              if (lastTurn == null) ...[
                FilledButton(
                  onPressed: () => _send(demoOpening),
                  child: const Text('정상 흐름 시작'),
                ),
                OutlinedButton(
                  onPressed: () => _send(demoInterruptedOpening),
                  child: const Text('스트림 중단 시연'),
                ),
              ] else if (lastTurn.reply.status != CounselTurnStatus.streaming)
                if (lastTurn.prompt == demoOpening &&
                    lastTurn.reply.status == CounselTurnStatus.complete)
                  FilledButton(
                    onPressed: () => _send(demoAnswer),
                    child: const Text('답변 보내기 · $demoAnswer'),
                  )
                else
                  OutlinedButton(
                    onPressed: () => setState(_turns.clear),
                    child: const Text('시연 선택으로 돌아가기'),
                  ),
            ],
          ),
        ),
      ),
    );
  }
}

class _TurnMessages extends StatelessWidget {
  const _TurnMessages({required this.prompt, required this.reply});

  final String prompt;
  final CounselTurnUpdate reply;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final status = switch (reply.status) {
      CounselTurnStatus.streaming => '응답 수신 중',
      CounselTurnStatus.complete => '완료',
      CounselTurnStatus.incomplete => '미완료',
    };
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Align(
          alignment: Alignment.centerRight,
          child: Chip(label: Text(prompt)),
        ),
        const SizedBox(height: 8),
        Card(
          margin: EdgeInsets.zero,
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (reply.text.isNotEmpty) Text(reply.text),
                Semantics(
                  liveRegion: true,
                  child: Text(status, style: theme.textTheme.labelMedium),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
