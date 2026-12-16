import 'package:flutter/material.dart';

import 'analysis_client.dart';
import 'analysis_models.dart';
import 'analysis_style.dart';

/// B3 삭제 확인. 삭제를 고르면 true.
Future<bool> confirmAnalysisDelete(
  BuildContext context, {
  required AnalysisFile file,
  required AnalysisKind kind,
}) async {
  final result = await showModalBottomSheet<bool>(
    context: context,
    showDragHandle: true,
    backgroundColor: Colors.white,
    isScrollControlled: true,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
    ),
    builder: (context) => _DeleteSheet(file: file, kind: kind),
  );
  return result ?? false;
}

class _DeleteSheet extends StatelessWidget {
  const _DeleteSheet({required this.file, required this.kind});

  final AnalysisFile file;
  final AnalysisKind kind;

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(24, 0, 24, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text(
              '판독 자료를 삭제할까요?',
              style: TextStyle(
                  color: analysisInk,
                  fontSize: 22,
                  fontWeight: FontWeight.w800),
            ),
            const SizedBox(height: 18),
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: const Color(0xFFFBF6F8),
                borderRadius: BorderRadius.circular(20),
              ),
              child: Row(
                children: [
                  _FileIcon(isImage: file.isImage),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          file.name,
                          style: const TextStyle(
                              color: analysisInk,
                              fontSize: 16,
                              fontWeight: FontWeight.w700),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          '${kind.label} 판독',
                          style: const TextStyle(
                              color: analysisMuted, fontSize: 14),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 18),
            const Text(
              '원본과 판독 결과, 요약이 모두 삭제돼요.\n이 요약을 연결한 상담도 이어갈 수 없어요.',
              style: TextStyle(color: analysisInk, fontSize: 15, height: 1.6),
            ),
            const SizedBox(height: 22),
            Row(
              children: [
                Expanded(
                  flex: 2,
                  child: OutlinedButton(
                    style: OutlinedButton.styleFrom(
                      minimumSize: const Size(0, 56),
                      shape: const StadiumBorder(),
                      foregroundColor: analysisInk,
                      side: const BorderSide(color: analysisBorder),
                      textStyle: const TextStyle(
                          fontSize: 16, fontWeight: FontWeight.w700),
                    ),
                    onPressed: () => Navigator.of(context).pop(false),
                    child: const Text('취소'),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  flex: 4,
                  child: AnalysisPrimaryButton(
                    label: '자료 삭제하기',
                    onPressed: () => Navigator.of(context).pop(true),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _FileIcon extends StatelessWidget {
  const _FileIcon({required this.isImage});

  final bool isImage;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 48,
      height: 48,
      decoration:
          const BoxDecoration(color: analysisPink, shape: BoxShape.circle),
      child: Icon(
        isImage ? Icons.image_outlined : Icons.description_outlined,
        color: analysisAccent,
      ),
    );
  }
}

/// 파일 아이콘 (B1 · 삭제 창 공용).
class AnalysisFileIcon extends StatelessWidget {
  const AnalysisFileIcon({super.key, required this.isImage});

  final bool isImage;

  @override
  Widget build(BuildContext context) => _FileIcon(isImage: isImage);
}
