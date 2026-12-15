// Timings are relative to the reaction cue, in milliseconds.
// Asset, emotion, line, blink, gaze, hands, final pose, tilt (degrees), jump height.
const Luv = DuoMotion.character('luv', '러브', [
  ["01-joy", "기쁨", "나까지 신난다!", true, 107, 157, 260, -3.8, 0.066],
  ["02-sad", "슬픔", "내가 다 속상해.", true, 140, 228, 467, 3.1, 0],
  ["03-flustered", "당황", "어떡해, 다 티 났나 봐.", false, 15, 87, 184, -4.4, 0.022],
  ["04-thinking", "고민", "어떻게 말해야 닿을까?", false, 48, 151, 343, -3.1, 0],
  ["05-flutter", "설렘", "나도 방금 두근거렸어.", true, 115, 192, 354, -3.6, 0.022],
  ["06-cheer", "응원", "네 편이야. 용기 내 봐!", false, 36, 126, 218, -4.2, 0.084],
  ["07-surprise", "놀람", "둘이 내일 만난다고?!", false, 0, 52, 142, 3.2, 0.05],
  ["08-sleepy", "졸림", "꿈에서도 응원할게…", false, 133, 268, 525, 3.2, 0]
]);
