enum CounselPersona {
  ppiyagi('ppiyagi', '삐약이', '분석형', '대화 속 단서를 짚어봐요.'),
  mongle('mongle', '몽글이', '공감형', '내 마음을 먼저 들어줘요.'),
  luvAndNot('luv-and-not', '러브 & 낫', '균형형', '마음과 상황을 함께 봐요.');

  const CounselPersona(this.id, this.displayName, this.style, this.description);

  final String id;
  final String displayName;
  final String style;
  final String description;

  String get cloudAsset => 'assets/counsel/$id.png';

  String get portraitAsset => 'assets/counsel/$id-portrait.png';

  List<CounselCharacter> get characters => switch (this) {
        ppiyagi => const [CounselCharacter.ppiyagi],
        mongle => const [CounselCharacter.mongle],
        luvAndNot => const [CounselCharacter.luv, CounselCharacter.not],
      };
}

enum CounselCharacter {
  ppiyagi('삐약이'),
  mongle('몽글이'),
  luv('러브'),
  not('낫');

  const CounselCharacter(this.displayName);
  final String displayName;
}
