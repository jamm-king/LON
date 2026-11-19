import 'package:flutter/material.dart';

import 'features/analysis/analysis_screen.dart';
import 'features/counsel/counsel_screen.dart';
import 'features/messenger/messenger_screen.dart';

void main() => runApp(const LonApp());

class LonApp extends StatelessWidget {
  const LonApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'LON',
      theme: ThemeData(colorSchemeSeed: Colors.pink),
      home: const HomeShell(),
    );
  }
}

class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _index = 0;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      // IndexedStack: 탭을 옮겨도 각 화면 상태(채팅 스크롤 등)를 유지한다
      body: IndexedStack(
        index: _index,
        children: const [CounselScreen(), AnalysisScreen(), MessengerScreen()],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.psychology_outlined), selectedIcon: Icon(Icons.psychology), label: '상담'),
          NavigationDestination(icon: Icon(Icons.fact_check_outlined), selectedIcon: Icon(Icons.fact_check), label: '판독'),
          NavigationDestination(icon: Icon(Icons.chat_bubble_outline), selectedIcon: Icon(Icons.chat_bubble), label: '메신저'),
        ],
      ),
    );
  }
}
