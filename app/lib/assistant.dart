import 'dart:convert';

import 'package:http/http.dart' as http;

import 'ai.dart';
import 'commands.dart';
import 'store.dart';

/// Asks the user to allow something the AI model wants to save.
typedef Approve = Future<bool> Function(String description);

Map<String, dynamic> _tool(String name, String description, Map<String, String> params) => {
      'type': 'function',
      'function': {
        'name': name,
        'description': description,
        'parameters': {
          'type': 'object',
          'required': params.keys.toList(),
          'properties': {
            for (final e in params.entries) e.key: {'type': 'string', 'description': e.value}
          },
        },
      },
    };

final _tools = [
  _tool('task_add', 'Add a task', {'title': 'task'}),
  _tool('remind', 'Remind the user later', {'minutes': 'minutes from now', 'title': 'what'}),
  _tool('remember', 'Save a fact about the user', {'text': 'fact'}),
];

class Assistant {
  Assistant(this.store, {http.Client? client, DateTime Function()? clock})
      : client = client ?? http.Client(),
        clock = clock ?? DateTime.now;

  final Store store;
  final http.Client client;
  final DateTime Function() clock;
  List<Provider> providers = [];

  String get wake => store.settings['wake'] as String? ?? 'jarvis';
  bool get shareMemory => store.settings['shareMemory'] == true;

  /// Commands typed by the user run directly; they are the user's own request.
  String run(Command command) {
    final a = command.args;
    switch (command.name) {
      case 'time':
        return clock().toString().substring(0, 16);
      case 'help':
        return helpText;
      case 'remember':
        return 'Saved memory #${store.addMemory(a['text']!.trim())}.';
      case 'memories':
        return _lines(store.memories, 'text', 'Nothing saved.');
      case 'forget':
        final ok = store.deleteMemory(int.tryParse(a['id']!) ?? -1);
        return ok ? 'Deleted memory #${a['id']}.' : 'No memory #${a['id']}.';
      case 'task_add':
        return 'Added task #${store.addTask(a['title']!.trim())}.';
      case 'tasks':
        return _lines(store.tasks, 'title', 'No open tasks.');
      case 'done':
        final ok = store.finishTask(int.tryParse(a['id']!) ?? -1);
        return ok ? 'Task #${a['id']} done.' : 'No open task #${a['id']}.';
      case 'remind':
        final minutes = int.tryParse(a['minutes'] ?? '') ?? 0;
        if (minutes < 1 || minutes > 525600) return 'Minutes must be between 1 and one year.';
        store.addTask(a['title']!.trim(), clock().add(Duration(minutes: minutes)));
        return 'I will remind you in $minutes minute(s), while the app is open.';
      default:
        return 'Unknown command.';
    }
  }

  String _lines(List<Map<String, dynamic>> rows, String key, String empty) =>
      rows.isEmpty ? empty : rows.map((r) => '#${r['id']} ${r[key]}').join('\n');

  Future<String> handle(String input, Approve approve) async {
    final command = parseCommand(input, wake);
    if (command != null) {
      final private = command.name != 'time' && command.name != 'help';
      store.addMessage('user', input, private: private);
      final reply = run(command);
      store.addMessage('assistant', reply, private: private);
      return reply;
    }
    store.addMessage('user', input);
    final errors = <String>[];
    for (final provider in providers) {
      try {
        final reply = await _converse(provider, approve);
        store.addMessage('assistant', reply.$1, private: reply.$2);
        return reply.$1;
      } on AiError catch (e) {
        errors.add(e.message);
      }
    }
    final reply = providers.isEmpty
        ? 'No AI model is set up. Add one in Settings, or type "help" for offline commands.'
        : 'The AI model could not be reached. ${errors.join('; ')}';
    store.addMessage('assistant', reply);
    return reply;
  }

  /// Returns the reply and whether it may contain private data.
  Future<(String, bool)> _converse(Provider provider, Approve approve) async {
    var private = false;
    var system = 'You are Jarvis, a concise and honest personal assistant. Reply in the '
        "user's language (English or Roman Urdu). Never claim an action happened without a "
        'tool result.';
    if ((provider.isLocal || shareMemory) && store.memories.isNotEmpty) {
      system += '\nFacts about the user:\n'
          '${store.memories.map((m) => '- ${m['text']}').join('\n')}';
      private = provider.isLocal;
    }
    final history = store.messages.where((m) => provider.isLocal || m['private'] != true).toList();
    if (history.any((m) => m['private'] == true)) private = true;
    final messages = <Map<String, dynamic>>[
      {'role': 'system', 'content': system},
      for (final m in history.skip(history.length > 20 ? history.length - 20 : 0))
        {'role': m['role'], 'content': m['content']},
    ];
    final done = <String>[];
    for (var step = 0; step < 5; step++) {
      final Map<String, dynamic> message;
      try {
        message = await provider.chat(client, messages, _tools);
      } on AiError {
        // After an action, do not retry elsewhere: it could be done twice.
        if (done.isEmpty) rethrow;
        return ('The model stopped responding. Already done: ${done.join(' ')}', private);
      }
      final calls = message['tool_calls'] as List?;
      if (calls == null || calls.isEmpty) {
        return (message['content'] as String? ?? '(empty reply)', private);
      }
      messages.add(message);
      for (final call in calls) {
        final result = await _call(call, approve);
        if (result.$2) done.add(result.$1);
        messages.add({
          'role': 'tool',
          'tool_call_id': call is Map ? '${call['id']}' : '',
          'content': result.$1,
        });
      }
    }
    return ('I stopped after too many steps. ${done.join(' ')}', private);
  }

  Future<(String, bool)> _call(Object? call, Approve approve) async {
    try {
      final function = (call as Map)['function'] as Map;
      final name = function['name'] as String;
      final raw = jsonDecode(function['arguments'] as String) as Map;
      final args = raw.map((k, v) => MapEntry('$k', '$v'));
      final needed = {
        'task_add': ['title'],
        'remind': ['minutes', 'title'],
        'remember': ['text'],
      }[name];
      if (needed == null || !needed.every(args.containsKey)) {
        return ('Error: invalid tool call', false);
      }
      if (!await approve('$name: ${args.values.join(', ')}')) {
        return ('The user denied this action.', false);
      }
      return (run(Command(name, args)), true);
    } on FormatException {
      return ('Error: invalid tool call', false);
    } on TypeError {
      return ('Error: invalid tool call', false);
    }
  }
}
