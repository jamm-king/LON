import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';

import 'discovery_client.dart';
import 'discovery_colors.dart';

/// D3 장소 또는 상품 상세. 닫으면 원래 화면 위치로 돌아간다 (Navigator.pop).
class RecommendationDetailScreen extends StatelessWidget {
  const RecommendationDetailScreen({super.key, required this.card});

  final RecommendationCard card;

  Future<void> _open(BuildContext context) async {
    final uri = card.externalUri;
    var opened = false;
    try {
      opened = await launchUrl(uri, mode: LaunchMode.externalApplication);
    } on Object {
      opened = false;
    }
    if (opened || !context.mounted) return;
    // 열 수 없는 환경에서는 링크를 복사해 장소명과 함께 남긴다 (docs/screens.md D3).
    await Clipboard.setData(ClipboardData(text: uri.toString()));
    if (!context.mounted) return;
    ScaffoldMessenger.of(context)
        .showSnackBar(const SnackBar(content: Text('링크를 열지 못해 복사했어요')));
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
            if (card.imageUrl != null) ...[
              ClipRRect(
                borderRadius: BorderRadius.circular(24),
                child: AspectRatio(
                  aspectRatio: 1.25,
                  child: Image.network(
                    card.imageUrl!,
                    fit: BoxFit.cover,
                    semanticLabel: card.title,
                    errorBuilder: (_, __, ___) => const ColoredBox(
                      color: DiscoveryColors.lightPink,
                      child: Icon(Icons.local_florist_outlined,
                          color: DiscoveryColors.accent, size: 48),
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 20),
            ],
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
            onPressed: () => _open(context),
            icon: const Icon(Icons.open_in_new),
            label: Text(card.isPlace ? '지도에서 보기' : '상품 상세 보기'),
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
        // shortcut: 지도 SDK 키가 없어 지도 대신 장소 표시만 둔다. 실제 지도는 하단 버튼으로 카카오맵을 연다.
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
              ? '위도 ${card.lat!.toStringAsFixed(4)}, 경도 ${card.lng!.toStringAsFixed(4)}'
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
