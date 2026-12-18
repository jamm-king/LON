import 'counsel_client.dart';
import 'counsel_persona.dart';

enum CounselExpression {
  neutral('경청'),
  joy('기쁨'),
  sad('슬픔'),
  flustered('당황'),
  thinking('고민'),
  flutter('설렘'),
  cheer('응원'),
  surprise('놀람'),
  sleepy('졸림');

  const CounselExpression(this.label);
  final String label;

  String assetFor(CounselCharacter character) =>
      'assets/counsel/expressions/${character.name}-$name.webp';

  // Match only a finished counselor reply. Empathy takes precedence over
  // encouragement when the same reply contains both.
  static CounselExpression forReply(CounselTurnUpdate reply) {
    if (reply.status != CounselTurnStatus.complete) return neutral;
    final text = reply.text.replaceAll(RegExp(r'\s+'), '');
    for (final rule in _cues.entries) {
      if (rule.value.any(text.contains)) return rule.key;
    }
    return neutral;
  }

  static const _cues = {
    sad: ['속상했겠', '속상하겠', '마음이아파요', '힘들었겠', '슬펐겠', '슬프겠', '😢'],
    flustered: ['당황했겠', '당황스러웠', '민망했겠', '난감했겠', '😳'],
    surprise: ['깜짝놀랐', '놀랐겠', '놀랍네요', '😮'],
    sleepy: ['푹쉬어', '푹쉬세요', '잘자요', '좋은꿈꿔', '편히자요', '졸리겠', '😴'],
    flutter: ['설레겠', '설레요', '설렜겠', '설레네요', '두근두근', '💓'],
    joy: ['축하해요', '축하드려', '기뻐요', '기쁘겠', '잘됐어요', '잘됐네요', '🥳'],
    cheer: ['응원해요', '힘내요', '힘내세요', '할수있어요', '물어보세요', '💪'],
    thinking: ['생각해볼까요', '고민해봐요', '살펴볼까요', '싶으세요?', '🤔'],
  };
}
