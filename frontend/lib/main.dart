import 'package:flutter/material.dart';

import 'features/analysis/analysis_screen.dart';
import 'features/counsel/counsel_screen.dart';
import 'features/messenger/messenger_screen.dart';

void main() => runApp(const LonApp());

Color _navigationItemColor(Set<WidgetState> states) {
  return states.contains(WidgetState.selected)
      ? const Color(0xFFCC2D5C)
      : const Color(0xFF745F6E);
}

class LonApp extends StatelessWidget {
  const LonApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'LON',
      theme: ThemeData(
        colorSchemeSeed: Colors.pink,
        navigationBarTheme: NavigationBarThemeData(
          backgroundColor: Colors.white,
          surfaceTintColor: Colors.transparent,
          indicatorColor: Colors.transparent,
          elevation: 0,
          iconTheme: WidgetStateProperty.resolveWith(
            (states) => IconThemeData(color: _navigationItemColor(states)),
          ),
          labelTextStyle: WidgetStateProperty.resolveWith(
            (states) => TextStyle(
              color: _navigationItemColor(states),
              fontSize: 12,
              fontWeight: FontWeight.w600,
            ),
          ),
        ),
      ),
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
          NavigationDestination(icon: Icon(Icons.psychology), label: '상담'),
          NavigationDestination(icon: Icon(Icons.fact_check), label: '판독'),
          NavigationDestination(icon: Icon(Icons.chat_bubble), label: '메신저'),
        ],
      ),
    );
  }
}
