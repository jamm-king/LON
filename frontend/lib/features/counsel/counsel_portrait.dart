import 'package:flutter/widgets.dart';

import 'counsel_expression.dart';
import 'counsel_persona.dart';

class CounselPortrait extends StatelessWidget {
  const CounselPortrait({
    super.key,
    required this.character,
    required this.expression,
    required this.size,
  });

  final CounselCharacter character;
  final CounselExpression expression;
  final double size;

  @override
  Widget build(BuildContext context) {
    final asset = expression.assetFor(character);
    return SizedBox.square(
      dimension: size,
      child: AnimatedSwitcher(
        duration: MediaQuery.disableAnimationsOf(context)
            ? Duration.zero
            : const Duration(milliseconds: 180),
        child: Image.asset(
          asset,
          key: ValueKey(asset),
          width: size,
          height: size,
          excludeFromSemantics: true,
        ),
      ),
    );
  }
}
