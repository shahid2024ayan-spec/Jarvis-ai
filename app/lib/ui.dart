import 'dart:async';

import 'package:flutter/material.dart';

import 'ai.dart';
import 'assistant.dart';
import 'services.dart';

class JarvisApp extends StatefulWidget {
  const JarvisApp({super.key, required this.assistant, required this.vault, required this.voice});
  final Assistant assistant;
  final KeyVault vault;
  final Voice voice;

  @override
  State<JarvisApp> createState() => _JarvisAppState();
}

class _JarvisAppState extends State<JarvisApp> {
  @override
  Widget build(BuildContext context) {
    final light = widget.assistant.store.settings['light'] == true;
    return MaterialApp(
      title: 'JARVIS',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(
              seedColor: const Color(0xFF35D0FF),
              brightness: light ? Brightness.light : Brightness.dark)),
      home: Home(
          assistant: widget.assistant,
          vault: widget.vault,
          voice: widget.voice,
          onTheme: () => setState(() {})),
    );
  }
}

class Home extends StatefulWidget {
  const Home(
      {super.key,
      required this.assistant,
      required this.vault,
      required this.voice,
      required this.onTheme});
  final Assistant assistant;
  final KeyVault vault;
  final Voice voice;
  final VoidCallback onTheme;

  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> {
  final input = TextEditingController();
  int page = 0;
  bool busy = false, listening = false;
  Timer? timer;

  Assistant get assistant => widget.assistant;

  @override
  void initState() {
    super.initState();
    loadProvider();
    timer = Timer.periodic(const Duration(seconds: 5), (_) => checkReminders());
  }

  @override
  void dispose() {
    timer?.cancel();
    input.dispose();
    super.dispose();
  }

  Future<void> loadProvider() async {
    final s = assistant.store.settings;
    final url = s['url'] as String? ?? '';
    final model = s['model'] as String? ?? '';
    final key = await widget.vault.read();
    assistant.providers =
        url.isEmpty || model.isEmpty ? [] : [Provider('AI', url, model, key)];
  }

  void checkReminders() {
    for (final title in assistant.store.popDue(DateTime.now())) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Reminder: $title'), duration: const Duration(seconds: 15)));
      widget.voice.speak('Reminder: $title');
    }
  }

  Future<bool> approve(String description) async {
    if (!mounted) return false;
    final ok = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (context) => AlertDialog(
        title: const Text('Allow this action?'),
        content: Text(description),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Deny')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Allow')),
        ],
      ),
    );
    return ok ?? false;
  }

  Future<void> send(String text) async {
    if (text.trim().isEmpty || busy) return;
    input.clear();
    setState(() => busy = true);
    try {
      final reply = await assistant.handle(text.trim(), approve);
      if (assistant.store.settings['speak'] == true) await widget.voice.speak(reply);
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> toggleMic() async {
    if (listening) {
      await widget.voice.stop();
      if (mounted) setState(() => listening = false);
      return;
    }
    setState(() => listening = true);
    final locale = assistant.store.settings['locale'] as String? ?? 'en_US';
    final ok = await widget.voice.listen(locale, send, () {
      if (mounted) setState(() => listening = false);
    });
    if (!ok && mounted) {
      setState(() => listening = false);
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Voice input is not available, or microphone permission was denied.')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final status = listening ? 'Listening' : (busy ? 'Thinking' : 'Ready');
    return Scaffold(
      appBar: AppBar(
        title: Text('JARVIS · $status'),
        actions: [
          if (page == 0)
            IconButton(
                tooltip: 'Clear chat',
                onPressed: () => setState(assistant.store.clearChat),
                icon: const Icon(Icons.delete_sweep_outlined)),
        ],
        bottom: busy || listening
            ? const PreferredSize(
                preferredSize: Size.fromHeight(4), child: LinearProgressIndicator())
            : null,
      ),
      body: SafeArea(
        child: switch (page) {
          0 => chat(),
          1 => items(assistant.store.tasks, 'title', 'No open tasks. Say "add task ..."',
              assistant.store.finishTask, Icons.check),
          2 => items(assistant.store.memories, 'text', 'Nothing saved. Say "remember ..."',
              assistant.store.deleteMemory, Icons.delete_outline),
          _ => SettingsPage(
              assistant: assistant,
              vault: widget.vault,
              onSaved: () async {
                await loadProvider();
                widget.onTheme();
              }),
        },
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: page,
        onDestinationSelected: (i) => setState(() => page = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.chat_outlined), label: 'Chat'),
          NavigationDestination(icon: Icon(Icons.checklist), label: 'Tasks'),
          NavigationDestination(icon: Icon(Icons.psychology_outlined), label: 'Memory'),
          NavigationDestination(icon: Icon(Icons.settings_outlined), label: 'Settings'),
        ],
      ),
    );
  }

  Widget chat() {
    final messages = assistant.store.messages;
    final colors = Theme.of(context).colorScheme;
    return Column(children: [
      Expanded(
        child: messages.isEmpty
            ? const Center(child: Text('Type "help" to see offline commands.'))
            : ListView.builder(
                reverse: true,
                padding: const EdgeInsets.all(12),
                itemCount: messages.length,
                itemBuilder: (context, i) {
                  final m = messages[messages.length - 1 - i];
                  final mine = m['role'] == 'user';
                  return Align(
                    alignment: mine ? Alignment.centerRight : Alignment.centerLeft,
                    child: Card(
                      color: mine ? colors.primaryContainer : colors.surfaceContainerHighest,
                      child: Padding(
                          padding: const EdgeInsets.all(12),
                          child: SelectableText(m['content'] as String)),
                    ),
                  );
                }),
      ),
      Padding(
        padding: const EdgeInsets.all(8),
        child: Row(children: [
          Expanded(
            child: TextField(
              controller: input,
              onSubmitted: send,
              decoration: const InputDecoration(
                  hintText: 'Message Jarvis', border: OutlineInputBorder()),
            ),
          ),
          IconButton(
              tooltip: 'Microphone',
              onPressed: toggleMic,
              icon: Icon(listening ? Icons.stop : Icons.mic_none)),
          IconButton.filled(
              tooltip: 'Send',
              onPressed: busy ? null : () => send(input.text),
              icon: const Icon(Icons.send)),
        ]),
      ),
    ]);
  }

  Widget items(List<Map<String, dynamic>> rows, String key, String empty,
      bool Function(int) remove, IconData icon) {
    if (rows.isEmpty) return Center(child: Text(empty));
    return ListView(children: [
      for (final r in rows)
        ListTile(
          title: Text(r[key] as String),
          subtitle: r['due'] == null
              ? null
              : Text(DateTime.fromMillisecondsSinceEpoch(r['due'] as int)
                  .toString()
                  .substring(0, 16)),
          trailing: IconButton(
              tooltip: 'Remove',
              icon: Icon(icon),
              onPressed: () => setState(() => remove(r['id'] as int))),
        ),
    ]);
  }
}

class SettingsPage extends StatefulWidget {
  const SettingsPage(
      {super.key, required this.assistant, required this.vault, required this.onSaved});
  final Assistant assistant;
  final KeyVault vault;
  final Future<void> Function() onSaved;

  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  late final Map<String, dynamic> s = widget.assistant.store.settings;
  late final url = TextEditingController(text: s['url'] as String? ?? '');
  late final model = TextEditingController(text: s['model'] as String? ?? '');
  late final wake = TextEditingController(text: widget.assistant.wake);
  final key = TextEditingController();

  @override
  void dispose() {
    for (final c in [url, model, wake, key]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> save() async {
    final messenger = ScaffoldMessenger.of(context);
    var note = 'Saved.';
    // A key must never follow a changed address to a different service.
    if (url.text.trim() != (s['url'] ?? '') && key.text.isEmpty) {
      await widget.vault.write('');
    }
    if (key.text.isNotEmpty && !await widget.vault.write(key.text.trim())) {
      note = 'Secure storage is unavailable; the key is kept only until you close the app.';
    }
    s['url'] = url.text.trim();
    s['model'] = model.text.trim();
    s['wake'] = wake.text.trim();
    widget.assistant.store.save();
    key.clear();
    await widget.onSaved();
    messenger.showSnackBar(SnackBar(content: Text(note)));
  }

  void toggle(String name, bool value) {
    setState(() => s[name] = value);
    widget.assistant.store.save();
    widget.onSaved();
  }

  Widget field(TextEditingController c, String label, {bool secret = false}) => Padding(
        padding: const EdgeInsets.only(bottom: 12),
        child: TextField(
            controller: c,
            obscureText: secret,
            autocorrect: false,
            decoration: InputDecoration(labelText: label, border: const OutlineInputBorder())),
      );

  @override
  Widget build(BuildContext context) {
    return ListView(padding: const EdgeInsets.all(16), children: [
      field(url, 'AI service address (https://.../v1)'),
      field(model, 'Model name'),
      field(key, 'API key (leave empty to keep the saved one)', secret: true),
      field(wake, 'Name you call the assistant'),
      FilledButton(onPressed: save, child: const Text('Save')),
      SwitchListTile(
          title: const Text('Speak replies'),
          value: s['speak'] == true,
          onChanged: (v) => toggle('speak', v)),
      SwitchListTile(
          title: const Text('Send saved memories to online AI'),
          value: s['shareMemory'] == true,
          onChanged: (v) => toggle('shareMemory', v)),
      SwitchListTile(
          title: const Text('Listen in Urdu'),
          value: s['locale'] == 'ur_PK',
          onChanged: (v) {
            setState(() => s['locale'] = v ? 'ur_PK' : 'en_US');
            widget.assistant.store.save();
          }),
      SwitchListTile(
          title: const Text('Light theme'),
          value: s['light'] == true,
          onChanged: (v) => toggle('light', v)),
    ]);
  }
}
