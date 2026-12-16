import 'package:flutter/material.dart';

import 'discovery_client.dart';
import 'discovery_colors.dart';

/// D1 매칭 목록. 메신저 탭(C) 본문에 넣는 위젯이라 Scaffold 가 없다.
///
/// ```dart
/// MatchList(onOpenRoom: (matchId) => /* C: POST /v1/rooms 후 C4 로 이동 */)
/// ```
/// can_chat 이 거짓이거나 onOpenRoom 이 없으면 대화 시작 버튼을 끈다.
class MatchList extends StatefulWidget {
  const MatchList(
      {super.key, this.onOpenRoom, this.client = const DiscoveryClient()});

  final void Function(String matchId)? onOpenRoom;
  final DiscoveryClient client;

  @override
  State<MatchList> createState() => _MatchListState();
}

class _MatchListState extends State<MatchList> {
  List<MatchItem>? _items;
  bool _failed = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  /// C 가 방 개설 직전 403 을 받으면 이것으로 목록을 갱신한다 (UC-07).
  Future<void> _load() async {
    setState(() {
      _items = null;
      _failed = false;
    });
    try {
      final items = await widget.client.matches();
      if (!mounted) return;
      setState(() => _items = items);
    } on Object {
      if (!mounted) return;
      setState(() => _failed = true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final items = _items;
    if (_failed) {
      return _Message(
        text: '매칭 목록을 불러오지 못했어요',
        action: OutlinedButton(onPressed: _load, child: const Text('다시 시도')),
      );
    }
    if (items == null) return const Center(child: CircularProgressIndicator());
    if (items.isEmpty) return const _Message(text: '아직 매칭된 상대가 없어요');

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.separated(
        padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 8),
        itemCount: items.length + 1,
        separatorBuilder: (_, index) => index == 0
            ? const SizedBox(height: 8)
            : const Divider(color: DiscoveryColors.line),
        itemBuilder: (context, index) {
          if (index == 0) {
            return Text.rich(
              TextSpan(
                text: '매칭된 상대 ',
                children: [
                  TextSpan(
                      text: '${items.length}',
                      style: const TextStyle(color: DiscoveryColors.accent))
                ],
              ),
              style: Theme.of(context)
                  .textTheme
                  .titleMedium
                  ?.copyWith(fontWeight: FontWeight.w800),
            );
          }
          return _MatchRow(
              item: items[index - 1], onOpenRoom: widget.onOpenRoom);
        },
      ),
    );
  }
}

class _MatchRow extends StatelessWidget {
  const _MatchRow({required this.item, required this.onOpenRoom});

  final MatchItem item;
  final void Function(String matchId)? onOpenRoom;

  @override
  Widget build(BuildContext context) {
    final open = onOpenRoom;
    final enabled = item.canChat && open != null;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 10),
      child: Row(
        children: [
          CircleAvatar(
            radius: 28,
            backgroundColor: DiscoveryColors.lightPink,
            child: Text(
              item.nickname.characters.first,
              style: const TextStyle(
                  color: DiscoveryColors.accent, fontWeight: FontWeight.w700),
            ),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(item.nickname,
                    style: Theme.of(context)
                        .textTheme
                        .titleMedium
                        ?.copyWith(fontWeight: FontWeight.w800)),
                Text(item.canChat ? '대화 가능' : '대화할 수 없어요',
                    style: const TextStyle(color: DiscoveryColors.subText)),
              ],
            ),
          ),
          FilledButton.tonal(
            style: FilledButton.styleFrom(
              backgroundColor: DiscoveryColors.lightPink,
              foregroundColor: DiscoveryColors.accent,
              shape: const StadiumBorder(),
            ),
            onPressed: enabled ? () => open(item.id) : null,
            child: const Text('대화 시작'),
          ),
        ],
      ),
    );
  }
}

class _Message extends StatelessWidget {
  const _Message({required this.text, this.action});

  final String text;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(text, style: const TextStyle(color: DiscoveryColors.subText)),
          if (action != null) ...[const SizedBox(height: 12), action!],
        ],
      ),
    );
  }
}
