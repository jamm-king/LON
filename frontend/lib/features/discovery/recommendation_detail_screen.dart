import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'discovery_client.dart';
import 'discovery_colors.dart';

/// D3 장소 또는 상품 상세. 닫으면 원래 화면 위치로 돌아간다 (Navigator.pop).
class RecommendationDetailScreen extends StatelessWidget {
  const RecommendationDetailScreen({super.key, required this.card});

  final RecommendationCard card;

  Future<void> _copyLink(BuildContext context) async {
    // shortcut: 외부 지도·상품 페이지를 여는 대신 링크를 복사한다. url_launcher 를 pubspec 에 넣으면 바로 열기로 바꾼다.
    await Clipboard.setData(ClipboardData(text: card.url));
    if (!context.mounted) return;
    ScaffoldMessenger.of(context)
        .showSnackBar(const SnackBar(content: Text('링크를 복사했어요')));
  }

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    return Scaffold(
      backgroundColor: Colors.white,
      appBar: AppBar(
        title: Text(card.isPlace ? '추천 장소' : '추천 선물'),
        centerTitle: true,
        backgroundColor: Colors.white,
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(22, 8, 22, 24),
          children: [
            if (card.subtitle != null)
              Text(
                card.subtitle!,
                style: textTheme.labelLarge?.copyWith(
                    color: DiscoveryColors.accent, fontWeight: FontWeight.w700),
              ),
            const SizedBox(height: 6),
            Text(
              card.title,
              style: textTheme.headlineSmall?.copyWith(
                  fontWeight: FontWeight.w800, color: DiscoveryColors.text),
            ),
            if (card.description != null) ...[
              const SizedBox(height: 10),
              Text(card.description!,
                  style: const TextStyle(
                      color: DiscoveryColors.subText, height: 1.6)),
            ],
            const Divider(height: 40, color: DiscoveryColors.line),
            if (card.isPlace)
              _PlaceLocation(card: card)
            else
              const _GiftNotice(),
          ],
        ),
      ),
      bottomNavigationBar: SafeArea(
        minimum: const EdgeInsets.fromLTRB(20, 0, 20, 16),
        child: SizedBox(
          height: 54,
          child: FilledButton.icon(
            style: FilledButton.styleFrom(
                backgroundColor: DiscoveryColors.accent,
                shape: const StadiumBorder()),
            onPressed: () => _copyLink(context),
            icon: const Icon(Icons.link),
            label: Text(card.isPlace ? '지도 링크 복사' : '상품 링크 복사'),
          ),
        ),
      ),
    );
  }
}

class _PlaceLocation extends StatelessWidget {
  const _PlaceLocation({required this.card});

  final RecommendationCard card;

  @override
  Widget build(BuildContext context) {
    final hasPosition = card.lat != null && card.lng != null;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('위치',
            style: Theme.of(context)
                .textTheme
                .titleMedium
                ?.copyWith(fontWeight: FontWeight.w800)),
        const SizedBox(height: 12),
        // shortcut: 지도 패키지가 없어 자리만 잡는다. 지도 실패 시에도 장소명은 남긴다 (docs/screens.md D3).
        Container(
          height: 160,
          decoration: BoxDecoration(
              color: DiscoveryColors.lightPink,
              borderRadius: BorderRadius.circular(20)),
          alignment: Alignment.center,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.location_on,
                  color: DiscoveryColors.accent, size: 36),
              Text(card.title,
                  style: const TextStyle(fontWeight: FontWeight.w700)),
            ],
          ),
        ),
        const SizedBox(height: 10),
        Text(
          hasPosition
              ? '좌표 ${card.lat!.toStringAsFixed(4)}, ${card.lng!.toStringAsFixed(4)} · 예시 위치'
              : '위치 정보가 없어요',
          style: const TextStyle(color: DiscoveryColors.subText),
        ),
      ],
    );
  }
}

class _GiftNotice extends StatelessWidget {
  const _GiftNotice();

  @override
  Widget build(BuildContext context) {
    // C-06 선물 전달 방식이 정해지기 전에는 구매·발송을 열지 않는다.
    return const Row(
      children: [
        Icon(Icons.storefront_outlined,
            size: 20, color: DiscoveryColors.subText),
        SizedBox(width: 8),
        Expanded(
            child: Text('가격과 재고는 판매처에서 확인해 주세요.',
                style: TextStyle(color: DiscoveryColors.subText))),
      ],
    );
  }
}
