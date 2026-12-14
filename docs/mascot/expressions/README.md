# Luv Or Not · 감정별 표정 32종

![네 캐릭터의 표정 비교](LON-expressions.png)

[전체 갤러리 열기](review-board.html)에서 표정을 클릭하면 크게 볼 수 있다. 선택한 그림은 브라우저가 로컬 저장을 허용하는 경우 같은 기기와 경로에서 다시 확인할 수 있다.

## 캐릭터별 표정 보드

| 캐릭터 | 보드 | 투명 배경 PNG | 디자인 기준 |
| --- | --- | --- | --- |
| 삐약이 | [표정과 대사](boards/ppiyagi.png) | [8장](ppiyagi/) | [하트 깃털, 돋보기, 스카프](../lineup/assets/ppiyagi.png) |
| 러브 | [표정과 대사](boards/luv.png) | [8장](luv/) | [하트 실루엣과 분홍 볼](../lineup/assets/luv.png) |
| 낫 | [표정과 대사](boards/not.png) | [8장](not/) | [오른쪽 위 말풍선 꼬리와 눈썹](../lineup/assets/not.png) |
| 몽글이 | [표정과 대사](boards/mongle.png) | [8장](mongle/) | [반투명 몸과 품에 안은 하트](../lineup/assets/mongle.png) |

## 파일 순서

모든 캐릭터에 같은 순서를 사용했다. 대사는 보드에서 말투를 비교하기 위한 예시다. 캐릭터 PNG에는 글자가 없어 다른 대사와도 조합할 수 있다.

| 순서 | 감정 | 파일명 |
| --- | --- | --- |
| 01 | 기쁨 | `01-joy.png` |
| 02 | 슬픔 | `02-sad.png` |
| 03 | 당황 | `03-flustered.png` |
| 04 | 고민 | `04-thinking.png` |
| 05 | 설렘 | `05-flutter.png` |
| 06 | 응원 | `06-cheer.png` |
| 07 | 놀람 | `07-surprise.png` |
| 08 | 졸림 | `08-sleepy.png` |

## 제작 기준

내장 ImageGen으로 각 표정을 만들 때마다 같은 캐릭터의 기준 이미지 한 장을 참조했다. [제작 프롬프트](prompts.json)의 `start`, 캐릭터의 `design`, 감정의 `emotion`, 해당 조합의 `gesture`, `end`를 공백으로 연결하면 각 이미지에 사용한 지시문을 확인할 수 있다. `refinement`가 있는 경우에는 첫 결과에 해당 지시를 한 번 더 적용했다.
