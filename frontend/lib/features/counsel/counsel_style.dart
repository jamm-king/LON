import 'package:flutter/material.dart';

const counselInk = Color(0xFF301A2C);
const counselMuted = Color(0xFF745F6E);
const counselAccent = Color(0xFFCC2D5C);
const counselPink = Color(0xFFFFF0F4);
const counselDivider = Color(0xFFF0E7EB);

const counselHeaderGradient = LinearGradient(
  begin: Alignment.topRight,
  end: Alignment.bottomLeft,
  colors: [Color(0xFFFFD7E9), Color(0xFFFFF4E4), Colors.white],
  stops: [0, 0.64, 1],
);

class CounselHeaderSurface extends StatelessWidget {
  const CounselHeaderSurface({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: const BoxDecoration(gradient: counselHeaderGradient),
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
