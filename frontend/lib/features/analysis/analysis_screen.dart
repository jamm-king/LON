import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';

import '../counsel/counsel_client.dart';
import '../counsel/counsel_screen.dart';
import 'analysis_client.dart';
import 'analysis_delete_sheet.dart';
import 'analysis_models.dart';
import 'analysis_progress_screen.dart';
import 'analysis_style.dart';
import 'analysis_text.dart';
import 'server_analysis_client.dart';

/// 판독 결과에서 상담을 시작할 때 부른다 (analysis_id 전달, INT-01).
typedef StartCounsel = void Function(BuildContext context, String analysisId);

/// 담당자 B: 카톡 분석 & 판독. B1 자료 선택.
class AnalysisScreen extends StatefulWidget {
  const AnalysisScreen({super.key, this.client, this.onStartCounsel});

  final AnalysisClient? client;

  /// 별도 이동 처리가 없으면 판독에 사용한 계정으로 상담사 선택 화면을 연다.
  final StartCounsel? onStartCounsel;

  @override
  State<AnalysisScreen> createState() => _AnalysisScreenState();
}

class _AnalysisScreenState extends State<AnalysisScreen> {
  late final AnalysisClient _client = widget.client ?? AnalysisClient();
  AnalysisKind _kind = AnalysisKind.interest;
  AnalysisFile? _file;
  XFile? _upload;
  bool get _server => widget.client == null && CounselClient.api.isNotEmpty;
  bool _submitting = false;
  String? _error;

  Future<void> _pick({required bool images}) async {
    if (_server) {
      const text = XTypeGroup(
          label: '카카오톡 대화',
          extensions: ['txt'],
          uniformTypeIdentifiers: ['public.plain-text']);
      const image = XTypeGroup(
          label: '대화 캡처',
          extensions: ['png', 'jpg', 'jpeg', 'webp'],
          uniformTypeIdentifiers: ['public.image']);
      try {
        final file =
            await openFile(acceptedTypeGroups: [images ? image : text]);
        if (file == null) return;
        final size = await file.length();
        if (!mounted) return;
        if (size == 0 || size > 10 * 1024 * 1024) {
          setState(() => _error =
              uploadErrorText(size == 0 ? 'EMPTY_FILE' : 'FILE_TOO_LARGE'));
          return;
        }
        setState(() {
          _upload = file;
          _file = AnalysisFile(
              name: file.name,
              description: '${(size / 1024).ceil()} KB',
              isImage: images,
              sampleKey: '');
          _error = null;
        });
      } on Exception {
        if (mounted) setState(() => _error = '파일을 열지 못했어요. 다시 선택해 주세요.');
      }
      return;
    }
    final picked = await showModalBottomSheet<AnalysisFile>(
      context: context,
      showDragHandle: true,
      backgroundColor: Colors.white,
      builder: (context) => _SamplePicker(images: images),
    );
    if (picked == null || !mounted) return;
    setState(() {
      _file = picked;
      _error = null;
    });
  }

  Future<void> _start() async {
    final file = _file;
    if (file == null || _submitting) return;
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      AnalysisResults client = _client;
      final signedIn = _server ? await signInForSession(context) : null;
      if (!mounted || (_server && signedIn == null)) return;
      final AnalysisTicket ticket;
      if (signedIn != null) {
        final server = ServerAnalysisClient(CounselClient.api, signedIn.token!);
        client = server;
        ticket = await server.upload(_kind, _upload!);
      } else {
        ticket = await _client.submit(_kind, file);
      }
      if (!mounted) return;
      await Navigator.of(context).push<void>(
        MaterialPageRoute(
          builder: (context) => AnalysisProgressScreen(
            client: client,
            analysisId: ticket.id,
            kind: _kind,
            file: file,
            onStartCounsel: widget.onStartCounsel ??
                (context, id) {
                  Navigator.of(context).push<void>(MaterialPageRoute(
                    builder: (_) => CounselScreen(
                      client: signedIn ?? const CounselClient(),
                      analysisId: id,
                    ),
                  ));
                },
          ),
        ),
      );
      if (mounted) {
        setState(() {
          _file = null;
          _upload = null;
        });
      }
    } on AnalysisUploadError catch (error) {
      if (mounted) setState(() => _error = uploadErrorText(error.code));
    } on Object {
      if (mounted) setState(() => _error = uploadErrorText(''));
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final file = _file;
    return Scaffold(
      backgroundColor: Colors.white,
      body: SafeArea(
        child: AnalysisPage(
          padding: const EdgeInsets.only(bottom: 24),
          children: [
            const _Intro(),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 24),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const SizedBox(height: 12),
                  const _SectionTitle('판독 유형'),
                  const SizedBox(height: 14),
                  Row(
                    children: [
                      for (final kind in AnalysisKind.values) ...[
                        if (kind != AnalysisKind.values.first)
                          const SizedBox(width: 12),
                        Expanded(
                          child: _KindOption(
                            kind: kind,
                            selected: _kind == kind,
                            onTap: _submitting
                                ? null
                                : () => setState(() => _kind = kind),
                          ),
                        ),
                      ],
                    ],
                  ),
                  const SizedBox(height: 32),
                  Row(
                    children: [
                      const Expanded(child: _SectionTitle('대화 자료')),
                      Text(
                        file == null ? '선택 전' : '파일 1개',
                        style:
                            const TextStyle(color: analysisMuted, fontSize: 15),
                      ),
                    ],
                  ),
                  const SizedBox(height: 14),
                  if (file != null)
                    _SelectedFile(
                      file: file,
                      onClear: _submitting
                          ? null
                          : () => setState(() {
                                _file = null;
                                _upload = null;
                              }),
                    )
                  else
                    const _EmptyFile(),
                  const SizedBox(height: 10),
                  Wrap(
                    alignment: WrapAlignment.center,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    spacing: 12,
                    children: [
                      _PickButton(
                        icon: Icons.upload_file_outlined,
                        label: '파일 선택',
                        onPressed:
                            _submitting ? null : () => _pick(images: false),
                      ),
                      const SizedBox(
                        height: 22,
                        child:
                            VerticalDivider(color: analysisDivider, width: 1),
                      ),
                      _PickButton(
                        icon: Icons.image_outlined,
                        label: '캡처 선택',
                        onPressed:
                            _submitting ? null : () => _pick(images: true),
                      ),
                    ],
                  ),
                  const Divider(height: 36, color: analysisDivider),
                  const Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(Icons.lock_outline, color: analysisMuted, size: 20),
                      SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          '판독을 시작하면 원본 파일이 저장돼요.\n판독 중이나 결과 화면에서 삭제할 수 있어요.',
                          style: TextStyle(
                              color: analysisMuted, fontSize: 14, height: 1.55),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
      bottomNavigationBar: AnalysisBottomBar(
        children: [
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Semantics(
                liveRegion: true,
                child: Text(
                  _error!,
                  textAlign: TextAlign.center,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ),
            ),
          AnalysisPrimaryButton(
            label: _submitting ? '접수하는 중…' : '판독 시작하기',
            onPressed: file == null || _submitting ? null : _start,
          ),
        ],
      ),
    );
  }
}

class _Intro extends StatelessWidget {
  const _Intro();

  @override
  Widget build(BuildContext context) {
    return AnalysisHeaderSurface(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(24, 14, 12, 10),
        child: Column(
          children: [
            Row(
              children: [
                const Expanded(
                  child: Text.rich(
                    TextSpan(
                      text: 'Luv ',
                      children: [
                        TextSpan(
                          text: 'Or',
                          style: TextStyle(
                              color: analysisAccent,
                              fontStyle: FontStyle.italic),
                        ),
                        TextSpan(text: ' Not'),
                      ],
                    ),
                    style: TextStyle(
                        color: analysisInk,
                        fontSize: 26,
                        fontWeight: FontWeight.w900),
                  ),
                ),
                const Text('대화 판독',
                    style: TextStyle(color: analysisMuted, fontSize: 15)),
                const SizedBox(width: 8),
                Semantics(
                  label: '계정',
                  child: Container(
                    width: 48,
                    height: 48,
                    decoration: BoxDecoration(
                      color: Colors.white,
                      shape: BoxShape.circle,
                      border: Border.all(color: analysisBorder),
                    ),
                    child: const Icon(Icons.person_outline, color: analysisInk),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            AnalysisArtRow(
              asset: ppiyagiCloud,
              artWidth: 160,
              artHeight: 150,
              text: const Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '어떤 마음이\n궁금한가요?',
                    style: TextStyle(
                      color: analysisInk,
                      fontSize: 30,
                      height: 1.25,
                      fontWeight: FontWeight.w900,
                      letterSpacing: -0.6,
                    ),
                  ),
                  SizedBox(height: 12),
                  Text(
                    '대화에서 함께\n단서를 찾아봐요.',
                    style: TextStyle(
                        color: analysisMuted, fontSize: 15, height: 1.55),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SectionTitle extends StatelessWidget {
  const _SectionTitle(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      header: true,
      child: Text(
        text,
        style: const TextStyle(
            color: analysisInk, fontSize: 19, fontWeight: FontWeight.w800),
      ),
    );
  }
}

class _KindOption extends StatelessWidget {
  const _KindOption(
      {required this.kind, required this.selected, required this.onTap});

  final AnalysisKind kind;
  final bool selected;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final color = selected ? analysisAccent : analysisInk;
    return Semantics(
      selected: selected,
      button: true,
      child: Material(
        color: selected ? analysisPink : Colors.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(18),
          side: BorderSide(
              color: selected ? analysisAccent : analysisBorder, width: 1.4),
        ),
        child: InkWell(
          borderRadius: BorderRadius.circular(18),
          onTap: onTap,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 64),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 14),
              child: Wrap(
                alignment: WrapAlignment.center,
                crossAxisAlignment: WrapCrossAlignment.center,
                spacing: 10,
                children: [
                  Icon(
                    kind == AnalysisKind.interest
                        ? Icons.favorite
                        : Icons.forum_outlined,
                    color: color,
                  ),
                  Text(
                    kind.label,
                    style: TextStyle(
                        color: color,
                        fontSize: 17,
                        fontWeight: FontWeight.w700),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _SelectedFile extends StatelessWidget {
  const _SelectedFile({required this.file, required this.onClear});

  final AnalysisFile file;
  final VoidCallback? onClear;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(16, 14, 4, 14),
      decoration: BoxDecoration(
        color: const Color(0xFFFFFAFB),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: analysisBorder),
      ),
      child: Row(
        children: [
          AnalysisFileIcon(isImage: file.isImage),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(file.name,
                    style: const TextStyle(
                        color: analysisInk,
                        fontSize: 17,
                        fontWeight: FontWeight.w700)),
                const SizedBox(height: 2),
                Text(file.description,
                    style: const TextStyle(color: analysisMuted, fontSize: 14)),
              ],
            ),
          ),
          IconButton(
            tooltip: '선택 취소',
            onPressed: onClear,
            icon: const Icon(Icons.close, color: analysisMuted),
          ),
        ],
      ),
    );
  }
}

class _EmptyFile extends StatelessWidget {
  const _EmptyFile();

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 22),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: analysisBorder),
      ),
      child: const Text(
        '카카오톡 대화 내보내기 파일이나\n대화 캡처 한 개를 골라 주세요.',
        textAlign: TextAlign.center,
        style: TextStyle(color: analysisMuted, fontSize: 14, height: 1.55),
      ),
    );
  }
}

class _PickButton extends StatelessWidget {
  const _PickButton(
      {required this.icon, required this.label, required this.onPressed});

  final IconData icon;
  final String label;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    return TextButton.icon(
      style: TextButton.styleFrom(
        foregroundColor: analysisInk,
        minimumSize: const Size(48, 48),
        textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
      ),
      onPressed: onPressed,
      icon: Icon(icon),
      label: Text(label),
    );
  }
}

/// 서버 주소 없이 실행할 때 사용하는 합성 자료 선택기.
class _SamplePicker extends StatelessWidget {
  const _SamplePicker({required this.images});

  final bool images;

  @override
  Widget build(BuildContext context) {
    final files =
        analysisSampleFiles.where((f) => f.isImage == images).toList();
    return SafeArea(
      child: ListView(
        shrinkWrap: true,
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(8, 0, 8, 8),
            child: Text(
              images ? '캡처 선택' : '파일 선택',
              style: const TextStyle(
                  color: analysisInk,
                  fontSize: 19,
                  fontWeight: FontWeight.w800),
            ),
          ),
          const Padding(
            padding: EdgeInsets.fromLTRB(8, 0, 8, 12),
            child: Text(
              '시연용 합성 대화예요.',
              style: TextStyle(color: analysisMuted, fontSize: 14),
            ),
          ),
          for (final file in files)
            ListTile(
              minTileHeight: 64,
              leading: AnalysisFileIcon(isImage: file.isImage),
              title: Text(file.name,
                  style: const TextStyle(fontWeight: FontWeight.w700)),
              subtitle: Text(file.description),
              onTap: () => Navigator.of(context).pop(file),
            ),
        ],
      ),
    );
  }
}
