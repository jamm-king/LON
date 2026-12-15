// Timings are relative to the reaction cue, in milliseconds.
// Asset, emotion, line, blink, gaze, hands, final pose, tilt (degrees), jump height.
const Not = DuoMotion.character('not', '낫', [
  ["01-joy", "기쁨", "잘 풀려서 다행이야.", true, 125, 210, 339, 2.4, 0.024],
  ["02-sad", "슬픔", "기대했던 만큼 아쉽네.", true, 147, 259, 476, 1.5, 0],
  ["03-flustered", "당황", "어… 그건 생각 못 했어.", false, 24, 118, 249, -2.8, 0],
  ["04-thinking", "고민", "다른 뜻도 있을까?", false, 51, 205, 392, 2.1, 0],
  ["05-flutter", "설렘", "나도 조금은 기대돼.", true, 140, 239, 441, -1.9, 0],
  ["06-cheer", "응원", "충분히 준비했어. 잘할 거야.", false, 46, 147, 292, 2.6, 0.032],
  ["07-surprise", "놀람", "벌써 답장이 왔다고?", false, 13, 87, 192, -1.7, 0.023],
  ["08-sleepy", "졸림", "한숨 자고 다시 생각하자…", false, 162, 306, 564, -1.85, 0]
]);
