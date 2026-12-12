import 'dart:convert';

import 'package:http/http.dart' as http;

class AiError implements Exception {
  AiError(this.message);
  final String message;
  @override
  String toString() => message;
}

/// Any OpenAI-compatible chat service.
class Provider {
  const Provider(this.name, this.baseUrl, this.model, this.apiKey);
  final String name, baseUrl, model, apiKey;

  bool get isLocal {
    final host = Uri.tryParse(baseUrl)?.host;
    return host == 'localhost' || host == '127.0.0.1' || host == '::1';
  }

  Future<Map<String, dynamic>> chat(http.Client client, List<Map<String, dynamic>> messages,
      List<Map<String, dynamic>> tools) async {
    final uri = Uri.tryParse('${baseUrl.replaceFirst(RegExp(r'/+$'), '')}/chat/completions');
    if (uri == null || !uri.hasAuthority) throw AiError('$name: invalid address');
    if (uri.scheme != 'https' && !isLocal) {
      throw AiError('$name: only https is allowed for remote services');
    }
    try {
      final response = await client
          .post(uri,
              headers: {
                'Content-Type': 'application/json',
                if (apiKey.isNotEmpty) 'Authorization': 'Bearer $apiKey',
              },
              body: jsonEncode({'model': model, 'messages': messages, 'tools': tools}))
          .timeout(const Duration(seconds: 60));
      if (response.statusCode != 200) throw AiError('$name: HTTP ${response.statusCode}');
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      return Map<String, dynamic>.from(body['choices'][0]['message'] as Map);
    } on AiError {
      rethrow;
    } catch (e) {
      throw AiError('$name: ${e.runtimeType}');
    }
  }
}
