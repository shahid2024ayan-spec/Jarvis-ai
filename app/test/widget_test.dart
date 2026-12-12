import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jarvis/assistant.dart';
import 'package:jarvis/services.dart';
import 'package:jarvis/store.dart';
import 'package:jarvis/ui.dart';

class MemoryVault implements KeyVault {
  String value = '';
  @override
  Future<String> read() async => value;
  @override
  Future<bool> write(String v) async {
    value = v;
    return true;
  }
}

class NoVoice implements Voice {
  @override
  Future<bool> listen(String l, void Function(String) t, void Function() d) async => false;
  @override
  Future<void> stop() async {}
  @override
  Future<void> speak(String text) async {}
}

void main() {
  testWidgets('add a task in chat and finish it on the Tasks page', (tester) async {
    final store = Store(null);
    await tester.pumpWidget(
        JarvisApp(assistant: Assistant(store), vault: MemoryVault(), voice: NoVoice()));
    await tester.enterText(find.byType(TextField), 'add task revise physics');
    await tester.tap(find.byTooltip('Send'));
    await tester.pumpAndSettle();
    expect(find.text('Added task #1.'), findsOneWidget);
    await tester.tap(find.text('Tasks'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Remove'));
    await tester.pumpAndSettle();
    expect(store.tasks, isEmpty);
    await tester.pumpWidget(const SizedBox()); // stops the reminder timer
  });
}
