import 'package:flutter/material.dart';

import '../discovery/match_list.dart';

/// 담당자 C: 메신저. 탭 첫 화면은 D 의 매칭 목록(D1)이다.
/// C4 대화방이 생기면 MatchTab(onRoomOpened: ...) 으로 방 이동을 연결한다.
class MessengerScreen extends StatelessWidget {
  const MessengerScreen({super.key});

  @override
  Widget build(BuildContext context) => const MatchTab();
}
