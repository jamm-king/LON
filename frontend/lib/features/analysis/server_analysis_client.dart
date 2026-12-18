import 'dart:convert';

import 'package:file_selector/file_selector.dart';
import 'package:http/http.dart' as http;

import 'analysis_client.dart';
import 'analysis_models.dart';

class ServerAnalysisClient implements AnalysisResults {
  ServerAnalysisClient(this.api, this.token);

  final String api;
  final String token;

  Future<Map<String, dynamic>> _send(http.BaseRequest request) async {
    request.headers['Authorization'] = 'Bearer $token';
    final client = http.Client();
    try {
      final response =
          await client.send(request).timeout(const Duration(seconds: 30));
      final data = jsonDecode(await response.stream
          .bytesToString()
          .timeout(const Duration(seconds: 30))) as Map<String, dynamic>;
      if (response.statusCode == 404) throw const AnalysisNotFound();
      if (response.statusCode >= 400) {
        throw AnalysisUploadError(data['code'] ?? '');
      }
      return data;
    } finally {
      client.close();
    }
  }

  Future<AnalysisTicket> upload(AnalysisKind kind, XFile file) async {
    final request = http.MultipartRequest('POST', Uri.parse('$api/v1/analyses'))
      ..fields['kind'] = kind.wire
      ..files.add(http.MultipartFile.fromBytes('file', await file.readAsBytes(),
          filename: file.name));
    final result = await _send(request);
    return (
      id: result['id'] as String,
      status: AnalysisStatus.fromWire(result['status'])
    );
  }

  @override
  Future<AnalysisView> fetch(String id) async {
    final result =
        await _send(http.Request('GET', Uri.parse('$api/v1/analyses/$id')));
    return AnalysisView.fromJson(result);
  }

  @override
  Future<void> delete(String id) async {
    await _send(http.Request('DELETE', Uri.parse('$api/v1/analyses/$id')));
  }
}
