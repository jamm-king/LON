import 'package:flutter/material.dart';

const analysisInk = Color(0xFF301A2C);
const analysisMuted = Color(0xFF745F6E);
const analysisAccent = Color(0xFFCC2D5C);
const analysisPink = Color(0xFFFFF0F4);
const analysisLavender = Color(0xFFF3EDFA);
const analysisPurple = Color(0xFF7B4FA0);
const analysisBorder = Color(0xFFF0DDE4);
const analysisDivider = Color(0xFFF0E7EB);

const ppiyagiCloud = 'assets/counsel/ppiyagi.png';
const ppiyagiPortrait = 'assets/counsel/ppiyagi-portrait.png';
const luvAndNotPortrait = 'assets/counsel/luv-and-not-portrait.png';

const analysisHeaderGradient = LinearGradient(
  begin: Alignment.topRight,
  end: Alignment.bottomLeft,
  colors: [Color(0xFFFFD7E9), Color(0xFFFFF4E4), Colors.white],
  stops: [0, 0.64, 1],
);

/// 위쪽 분홍 그라데이션 배경.
class AnalysisHeaderSurface extends StatelessWidget {
  const AnalysisHeaderSurface({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: const BoxDecoration(gradient: analysisHeaderGradient),
      child: DecoratedBox(
        decoration: const BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [Color(0x00FFFFFF), Colors.white],
            stops: [0.46, 1],
          ),
        ),
        child: child,
      ),
    );
  }
}

/// 제목 옆 캐릭터. 글자가 130% 이상이면 그림을 위로 올린다.
class AnalysisArtRow extends StatelessWidget {
  const AnalysisArtRow({
    super.key,
    required this.text,
    required this.asset,
    this.artWidth = 140,
    this.artHeight = 160,
  });

  final Widget text;
  final String asset;
  final double artWidth;
  final double artHeight;

  @override
  Widget build(BuildContext context) {
    final large = MediaQuery.textScalerOf(context).scale(10) >= 13;
    final art = Image.asset(
      asset,
      width: artWidth,
      height: large ? artHeight * 0.75 : artHeight,
      fit: BoxFit.contain,
      excludeFromSemantics: true,
    );
    if (large) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Align(alignment: Alignment.centerRight, child: art),
          const SizedBox(height: 8),
          text,
        ],
      );
    }
    return Row(
      children: [
        Expanded(child: text),
        const SizedBox(width: 8),
        art,
      ],
    );
  }
}

/// 하단 주 버튼 (시안의 진분홍 알약 버튼).
class AnalysisPrimaryButton extends StatelessWidget {
  const AnalysisPrimaryButton({
    super.key,
    required this.label,
    required this.onPressed,
  });

  final String label;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    return FilledButton(
      style: FilledButton.styleFrom(
        minimumSize: const Size(0, 56),
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
        backgroundColor: analysisAccent,
        foregroundColor: Colors.white,
        disabledBackgroundColor: const Color(0xFFE9C9D3),
        disabledForegroundColor: Colors.white,
        shape: const StadiumBorder(),
        textStyle: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
      ),
      onPressed: onPressed,
      child: Text(label, textAlign: TextAlign.center),
    );
  }
}

/// 하단 고정 영역.
class AnalysisBottomBar extends StatelessWidget {
  const AnalysisBottomBar({super.key, required this.children});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    return SafeArea(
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
              children: children,
            ),
          ),
        ),
      ),
    );
  }
}

/// 안쪽 화면 상단: 뒤로 · 제목 · 삭제.
PreferredSizeWidget analysisAppBar(
  BuildContext context, {
  required String title,
  VoidCallback? onDelete,
}) {
  return AppBar(
    backgroundColor: Colors.transparent,
    surfaceTintColor: Colors.transparent,
    foregroundColor: analysisInk,
    centerTitle: true,
    title: Text(
      title,
      style: const TextStyle(
          fontSize: 19, fontWeight: FontWeight.w800, color: analysisInk),
    ),
    actions: [
      if (onDelete != null)
        TextButton(
          onPressed: onDelete,
          style: TextButton.styleFrom(
            foregroundColor: analysisAccent,
            minimumSize: const Size(48, 48),
            textStyle:
                const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
          ),
          child: const Text('삭제'),
        ),
      const SizedBox(width: 8),
    ],
  );
}

/// 가운데 맞춘 최대 폭.
class AnalysisPage extends StatelessWidget {
  const AnalysisPage({super.key, required this.children, this.padding});

  final List<Widget> children;
  final EdgeInsetsGeometry? padding;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 620),
        child: ListView(
          padding: padding ?? const EdgeInsets.fromLTRB(24, 8, 24, 24),
          children: children,
        ),
      ),
    );
  }
}
