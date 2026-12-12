import 'dart:io';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:speech_to_text/speech_to_text.dart';

/// API key storage, backed by the operating system's secure store.
abstract class KeyVault {
  Future<String> read();
  Future<bool> write(String value);
}

class SecureVault implements KeyVault {
  final _storage = const FlutterSecureStorage();
  String _session = '';

  @override
  Future<String> read() async {
    try {
      return await _storage.read(key: 'api_key') ?? _session;
    } catch (_) {
      return _session;
    }
  }

  @override
  Future<bool> write(String value) async {
    _session = value;
    try {
      await _storage.write(key: 'api_key', value: value);
      return true;
    } catch (_) {
      return false; // kept in memory until the app closes
    }
  }
}

abstract class Voice {
  Future<bool> listen(String locale, void Function(String text) onText, void Function() onDone);
  Future<void> stop();
  Future<void> speak(String text);
}

class DeviceVoice implements Voice {
  final _speech = SpeechToText();
  FlutterTts? _tts;
  void Function()? _done;

  @override
  Future<bool> listen(
      String locale, void Function(String) onText, void Function() onDone) async {
    _done = onDone;
    try {
      final ready = await _speech.initialize(
        onStatus: (s) {
          if (s == 'done' || s == 'notListening') _done?.call();
        },
        onError: (_) => _done?.call(),
      );
      if (!ready) return false;
      await _speech.listen(
        onResult: (r) {
          if (r.finalResult) onText(r.recognizedWords);
        },
        listenOptions: SpeechListenOptions(partialResults: false),
        localeId: locale,
      );
      return true;
    } catch (_) {
      return false;
    }
  }

  @override
  Future<void> stop() async {
    try {
      await _speech.stop();
    } catch (_) {}
  }

  @override
  Future<void> speak(String text) async {
    if (Platform.isLinux) return; // the speech plugin has no Linux support
    try {
      await (_tts ??= FlutterTts()).speak(text.length > 600 ? text.substring(0, 600) : text);
    } catch (_) {}
  }
}
