import 'dart:io';

import 'package:flutter/material.dart';
import 'package:path_provider/path_provider.dart';

import 'assistant.dart';
import 'services.dart';
import 'store.dart';
import 'ui.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final folder = await getApplicationSupportDirectory();
  final store = Store(File('${folder.path}${Platform.pathSeparator}jarvis.json'));
  runApp(JarvisApp(assistant: Assistant(store), vault: SecureVault(), voice: DeviceVoice()));
}
