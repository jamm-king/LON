import 'dart:ui' as ui;

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:lon_app/features/counsel/counsel_client.dart';
import 'package:lon_app/features/counsel/counsel_demo.dart';
import 'package:lon_app/features/counsel/counsel_expression.dart';
import 'package:lon_app/features/counsel/counsel_persona.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('상담 예시의 완성된 답변이 여덟 표정에 각각 대응한다', () {
    for (final (index, example) in counselExamples.entries.indexed) {
      final text = example.value.deltas.join();
      expect(
        CounselExpression.forReply(
            (text: text, hints: noHints, status: CounselTurnStatus.complete)),
        CounselExpression.values[index + 1],
        reason: example.key,
      );
    }
    expect(counselExamples, hasLength(8));
  });

  test('수신 중이거나 중단된 답변은 감정 단서가 있어도 경청 표정을 유지한다', () {
    for (final status in [
      CounselTurnStatus.streaming,
      CounselTurnStatus.incomplete
    ]) {
      expect(
        CounselExpression.forReply(
            (text: '축하해요!', status: status, hints: noHints)),
        CounselExpression.neutral,
      );
    }
  });

  test('복합적인 답변에서는 공감을 우선하고 단서가 없으면 경청한다', () {
    for (final entry in {
      '많이 힘들었겠어요. 앞으로의 선택을 응원해요.': CounselExpression.sad,
      '오늘은 푹  쉬세요.': CounselExpression.sleepy,
      '함께할게요 💪': CounselExpression.cheer,
      '설레지 않으셨군요.': CounselExpression.neutral,
      '속상했던 건 아니군요.': CounselExpression.neutral,
      '잘됐다고 단정하기는 어려워요.': CounselExpression.neutral,
      '천천히 말씀해 주세요.': CounselExpression.neutral,
      '': CounselExpression.neutral,
    }.entries) {
      expect(
        CounselExpression.forReply((
          text: entry.key,
          hints: noHints,
          status: CounselTurnStatus.complete
        )),
        entry.value,
        reason: entry.key,
      );
    }
  });

  test('네 캐릭터의 경청 및 감정 표정 36종을 번들에서 읽고 디코딩한다', () async {
    final paths = <String>{};
    for (final character in CounselCharacter.values) {
      for (final expression in CounselExpression.values) {
        final path = expression.assetFor(character);
        expect(paths.add(path), isTrue, reason: path);
        final data = await rootBundle.load(path);
        final codec = await ui.instantiateImageCodec(data.buffer.asUint8List(
          data.offsetInBytes,
          data.lengthInBytes,
        ));
        final frame = await codec.getNextFrame();
        expect(frame.image.width, frame.image.height, reason: path);
        frame.image.dispose();
        codec.dispose();
      }
    }
    expect(paths, hasLength(36));
  });
}
