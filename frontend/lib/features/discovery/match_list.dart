import 'package:flutter/material.dart';

import '../counsel/counsel_screen.dart' show signInForSession;
import 'discovery_client.dart';
import 'discovery_colors.dart';

/// C 가 대화방(C4)을 여는 동작. 방 ID 를 받아 화면을 이동한다.
typedef RoomOpened = void Function(
    BuildContext context, MatchItem match, String roomId);

/// D1 메신저 탭 첫 화면: 인사 머리말과 매칭 목록.
///
/// 서버 주소(COUNSEL_API_URL)가 있으면 로그인 후 서버의 매칭을, 없으면 합성 매칭을 보여준다.
/// C 는 C4 가 생기면 `MatchTab(onRoomOpened: ...)` 로 대화방 이동을 연결한다.
class MatchTab extends StatefulWidget {
  const MatchTab({super.key, this.onRoomOpened});

  final RoomOpened? onRoomOpened;

  @override
  State<MatchTab> createState() => _MatchTabState();
}

class _MatchTabState extends State<MatchTab> {
  DiscoveryClient? _client =
      DiscoveryClient.apiUrl.isEmpty ? const DiscoveryClient() : null;

  Future<void> _signIn() async {
    try {
      final signedIn = await signInForSession(context);
      if (signedIn == null || !mounted) return;
      setState(() => _client = DiscoveryClient(token: signedIn.token));
    } on Object {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('로그인하지 못했어요. 이메일과 비밀번호를 확인해 주세요.')));
    }
  }

  /// 토큰 만료(401). 로그인 상태를 지우고 로그인 버튼으로 돌아간다.
  void _sessionExpired() {
    if (!mounted) return;
    setState(() => _client = null);
    ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('로그인이 만료됐어요. 다시 로그인해 주세요.')));
  }

  @override
  Widget build(BuildContext context) {
    final client = _client;
    return Scaffold(
      backgroundColor: Colors.white,
      body: SafeArea(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const _Header(),
            Expanded(
              child: client == null
                  ? _Message(
                      text: '로그인하면 매칭된 상대를 볼 수 있어요',
                      action: FilledButton(
                        style: FilledButton.styleFrom(
                            backgroundColor: DiscoveryColors.accent),
                        onPressed: _signIn,
                        child: const Text('로그인'),
                      ),
                    )
                  : MatchList(
                      key: ValueKey(client.token),
                      client: client,
                      onRoomOpened: widget.onRoomOpened,
                      onSessionExpired: _sessionExpired,
                    ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header();

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Container(
      padding: const EdgeInsets.fromLTRB(22, 16, 12, 8),
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [Color(0xFFFFF4E4), Color(0xFFFFD7E9), Colors.white],
        ),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('반가운 인사를\n건네 볼까요?',
                    style: textTheme.headlineSmall?.copyWith(
                        fontWeight: FontWeight.w800,
                        color: DiscoveryColors.text)),
                const SizedBox(height: 8),
                const Text('매칭된 상대와\n이야기를 나눠 보세요.',
                    style: TextStyle(color: DiscoveryColors.subText)),
              ],
            ),
          ),
          Image.asset('assets/counsel/mongle.png',
              height: 130, excludeFromSemantics: true),
        ],
      ),
    );
  }
}

/// D1 매칭 목록. can_chat 이 거짓이면 대화 시작 버튼을 끈다.
class MatchList extends StatefulWidget {
  const MatchList(
      {super.key,
      this.onRoomOpened,
      this.onSessionExpired,
      this.client = const DiscoveryClient()});

  final RoomOpened? onRoomOpened;

  /// 401 을 받으면 부른다 (MatchTab 은 로그인 화면으로 돌아간다).
  final VoidCallback? onSessionExpired;
  final DiscoveryClient client;

  @override
  State<MatchList> createState() => _MatchListState();
}

class _MatchListState extends State<MatchList> {
  List<MatchItem>? _items;
  bool _failed = false;
  bool _expired = false; // 401: 같은 토큰으로 다시 시도하지 않는다
  String? _opening; // 방을 여는 중인 매칭 ID

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _items = null;
      _failed = false;
    });
    try {
      final items = await widget.client.matches();
      if (!mounted) return;
      setState(() => _items = items);
    } on SessionExpired {
      _markExpired();
    } on Object {
      if (!mounted) return;
      setState(() => _failed = true);
    }
  }

  void _markExpired() {
    if (!mounted) return;
    setState(() => _expired = true);
    widget.onSessionExpired?.call();
  }

  Future<void> _open(MatchItem item) async {
    setState(() => _opening = item.id);
    final messenger = ScaffoldMessenger.of(context);
    try {
      final roomId = await widget.client.openRoom(item.id);
      if (!mounted) return;
      final opened = widget.onRoomOpened;
      if (opened != null) {
        opened(context, item, roomId);
      } else {
        // shortcut: C4 대화방 화면이 아직 없어 방이 열렸다는 안내만 한다.
        messenger.showSnackBar(SnackBar(
            content: Text('${item.nickname}님과의 대화방을 열었어요 (대화방 화면 준비 중)')));
      }
    } on ChatNotAllowed {
      // 개설 직전 권한이 바뀌었으면 목록을 갱신한다 (UC-07).
      messenger.showSnackBar(
          const SnackBar(content: Text('지금은 대화할 수 없는 상대예요. 목록을 새로 고쳤어요.')));
      if (mounted) await _load();
    } on SessionExpired {
      _markExpired();
    } on Object {
      messenger.showSnackBar(
          const SnackBar(content: Text('대화방을 열지 못했어요. 다시 시도해 주세요.')));
    } finally {
      if (mounted) setState(() => _opening = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    final items = _items;
    if (_expired) return const _Message(text: '로그인이 만료됐어요. 다시 로그인해 주세요.');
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
          final item = items[index - 1];
          return _MatchRow(
            item: item,
            opening: _opening == item.id,
            onOpen: item.canChat && _opening == null ? () => _open(item) : null,
          );
        },
      ),
    );
  }
}

class _MatchRow extends StatelessWidget {
  const _MatchRow(
      {required this.item, required this.opening, required this.onOpen});

  final MatchItem item;
  final bool opening;
  final VoidCallback? onOpen;

  @override
  Widget build(BuildContext context) {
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
              minimumSize: const Size(48, 48), // 터치 영역
            ),
            onPressed: onOpen,
            child: Text(opening ? '여는 중' : '대화 시작'),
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
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(text,
                textAlign: TextAlign.center,
                style: const TextStyle(color: DiscoveryColors.subText)),
            if (action != null) ...[const SizedBox(height: 12), action!],
          ],
        ),
      ),
    );
  }
}
