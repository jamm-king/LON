import 'package:flutter/material.dart';

import 'discovery_client.dart';
import 'discovery_colors.dart';
import 'recommendation_detail_screen.dart';

/// D2 추천 카드 묶음. A2(상담)·B3(판독) 본문 아래에 hints 만 넘겨서 넣는다.
///
/// ```dart
/// RecommendationCards(hints: [(kind: 'place', keyword: '성수동 디저트')])
/// ```
/// hints 가 비어 있으면 아무것도 그리지 않는다. 키워드별로 따로 불러오고,
/// 한 키워드가 실패해도 다른 카드와 본문은 그대로 둔다 (docs/states.md 추천 카드).
class RecommendationCards extends StatefulWidget {
  const RecommendationCards(
      {super.key, required this.hints, this.client = const DiscoveryClient()});

  final List<RecommendationHint> hints;
  final DiscoveryClient client;

  @override
  State<RecommendationCards> createState() => _RecommendationCardsState();
}

enum _Status { loading, visible, empty, failed }

typedef _Slot = ({_Status status, List<RecommendationCard> cards});

class _RecommendationCardsState extends State<RecommendationCards> {
  late List<_Slot> _slots;
  int _generation = 0; // hints 가 바뀐 뒤 늦게 온 응답을 버린다

  @override
  void initState() {
    super.initState();
    _loadAll();
  }

  @override
  void didUpdateWidget(RecommendationCards oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!_sameHints(oldWidget.hints, widget.hints)) _loadAll();
  }

  bool _sameHints(List<RecommendationHint> a, List<RecommendationHint> b) {
    if (a.length != b.length) return false;
    for (var i = 0; i < a.length; i++) {
      if (a[i] != b[i]) return false;
    }
    return true;
  }

  void _loadAll() {
    _generation++;
    _slots = [
      for (final _ in widget.hints)
        (status: _Status.loading, cards: const <RecommendationCard>[])
    ];
    for (var i = 0; i < widget.hints.length; i++) {
      _load(i);
    }
  }

  Future<void> _load(int index) async {
    final generation = _generation;
    _Slot result;
    try {
      final cards = await widget.client.recommend(widget.hints[index]);
      result = (
        status: cards.isEmpty ? _Status.empty : _Status.visible,
        cards: cards
      );
    } on DiscoveryUnavailable {
      result = (status: _Status.failed, cards: const []);
    }
    if (!mounted || generation != _generation) return;
    setState(() => _slots[index] = result);
  }

  void _retry(int index) {
    setState(() => _slots[index] = (status: _Status.loading, cards: const []));
    _load(index);
  }

  @override
  Widget build(BuildContext context) {
    if (widget.hints.isEmpty) return const SizedBox.shrink();
    final textTheme = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          '이번 약속에 어울리는 추천',
          style: textTheme.titleMedium?.copyWith(
              fontWeight: FontWeight.w800, color: DiscoveryColors.text),
        ),
        const SizedBox(height: 12),
        for (var i = 0; i < _slots.length; i++) ..._buildSlot(context, i),
      ],
    );
  }

  List<Widget> _buildSlot(BuildContext context, int index) {
    final slot = _slots[index];
    final keyword = widget.hints[index].keyword;
    return switch (slot.status) {
      _Status.visible => [
          for (final card in slot.cards)
            Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: RecommendationTile(card: card)),
        ],
      _Status.loading => [
          _StatusLine(icon: null, text: '‘$keyword’ 추천을 찾고 있어요')
        ],
      _Status.empty => [
          _StatusLine(icon: Icons.search_off, text: '‘$keyword’에 맞는 추천이 아직 없어요')
        ],
      _Status.failed => [
          _StatusLine(
            icon: Icons.error_outline,
            text: '‘$keyword’ 추천을 불러오지 못했어요',
            action: TextButton(
                onPressed: () => _retry(index), child: const Text('다시 검색')),
          ),
        ],
    };
  }
}

class _StatusLine extends StatelessWidget {
  const _StatusLine({required this.icon, required this.text, this.action});

  final IconData? icon;
  final String text;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      liveRegion: true,
      child: Padding(
        padding: const EdgeInsets.only(bottom: 12),
        child: Row(
          children: [
            if (icon == null)
              const SizedBox.square(
                  dimension: 18,
                  child: CircularProgressIndicator(strokeWidth: 2))
            else
              Icon(icon, size: 20, color: DiscoveryColors.subText),
            const SizedBox(width: 10),
            Expanded(
                child: Text(text,
                    style: const TextStyle(color: DiscoveryColors.subText))),
            if (action != null) action!,
          ],
        ),
      ),
    );
  }
}

/// 카드 한 장. 누르면 D3 상세로 간다.
class RecommendationTile extends StatelessWidget {
  const RecommendationTile({super.key, required this.card});

  final RecommendationCard card;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Material(
      color: Colors.white,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: const BorderSide(color: DiscoveryColors.line, width: 1.5),
      ),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute<void>(
              builder: (_) => RecommendationDetailScreen(card: card)),
        ),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Row(
            children: [
              ClipRRect(
                borderRadius: BorderRadius.circular(14),
                child: SizedBox.square(
                  dimension: 64,
                  child: card.imageUrl == null
                      ? _Thumbnail(card: card)
                      : Image.network(card.imageUrl!,
                          fit: BoxFit.cover,
                          errorBuilder: (_, __, ___) => _Thumbnail(card: card)),
                ),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      card.isPlace ? '데이트 장소' : '선물',
                      style: textTheme.labelMedium?.copyWith(
                          color: DiscoveryColors.accent,
                          fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      card.title,
                      style: textTheme.titleMedium?.copyWith(
                          fontWeight: FontWeight.w800,
                          color: DiscoveryColors.text),
                    ),
                    if (card.subtitle != null)
                      Text(card.subtitle!,
                          style:
                              const TextStyle(color: DiscoveryColors.subText)),
                  ],
                ),
              ),
              const Icon(Icons.chevron_right, color: DiscoveryColors.subText),
            ],
          ),
        ),
      ),
    );
  }
}

class _Thumbnail extends StatelessWidget {
  const _Thumbnail({required this.card});

  final RecommendationCard card;

  @override
  Widget build(BuildContext context) {
    return ColoredBox(
      color: DiscoveryColors.lightPink,
      child: Icon(
        card.isPlace ? Icons.local_cafe_outlined : Icons.local_florist_outlined,
        color: DiscoveryColors.accent,
      ),
    );
  }
}
