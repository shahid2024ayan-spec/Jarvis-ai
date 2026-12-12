import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:jarvis/ai.dart';
import 'package:jarvis/assistant.dart';
import 'package:jarvis/commands.dart';
import 'package:jarvis/store.dart';

Future<bool> yes(String _) async => true;
Future<bool> no(String _) async => false;

http.Response reply(Map<String, dynamic> message) => http.Response(
    jsonEncode({
      'choices': [
        {'message': message}
      ]
    }),
    200);

Map<String, dynamic> call(String name, Map<String, String> args) => {
      'role': 'assistant',
      'content': null,
      'tool_calls': [
        {
          'id': 'c1',
          'type': 'function',
          'function': {'name': name, 'arguments': jsonEncode(args)}
        }
      ]
    };

const cloud = Provider('cloud', 'https://example.com/v1', 'm', 'k');

void main() {
  test('parses English and Roman Urdu', () {
    expect(parseCommand('Hey Jarvis, time kya hua hai?')!.name, 'time');
    expect(parseCommand('yaad rakho ke mujhe chai pasand hai')!.args['text'],
        'mujhe chai pasand hai');
    expect(parseCommand('10 minute baad paani peena yaad dilana')!.name, 'remind');
    expect(parseCommand('friday mere tasks', 'friday')!.name, 'tasks');
    expect(parseCommand('explain gravity'), isNull);
  });

  test('data survives a restart, and a damaged file is kept', () {
    final dir = Directory.systemTemp.createTempSync();
    final file = File('${dir.path}/j.json');
    Store(file).addMemory('tea');
    expect(Store(file).memories.single['text'], 'tea');
    file.writeAsStringSync('{broken');
    expect(Store(file).memories, isEmpty);
    expect(dir.listSync().any((f) => f.path.contains('damaged')), isTrue);
    dir.deleteSync(recursive: true);
  });

  test('reminders fire once', () {
    final a = Assistant(Store(null), clock: () => DateTime(2030));
    a.run(parseCommand('remind me in 5 minutes to stretch')!);
    expect(a.store.popDue(DateTime(2030)), isEmpty);
    expect(a.store.popDue(DateTime(2030, 1, 1, 0, 6)), ['stretch']);
    expect(a.store.popDue(DateTime(2030, 1, 1, 0, 6)), isEmpty);
  });

  test('model actions need approval', () async {
    var step = 0;
    final client = MockClient((_) async => step++ % 2 == 0
        ? reply(call('task_add', {'title': 'x'}))
        : reply({'role': 'assistant', 'content': 'ok'}));
    final a = Assistant(Store(null), client: client)..providers = [cloud];
    await a.handle('please add something', no);
    expect(a.store.tasks, isEmpty);
    await a.handle('please add something', yes);
    expect(a.store.tasks.single['title'], 'x');
  });

  test('private data stays away from online AI by default', () async {
    final bodies = <String>[];
    final client = MockClient((request) async {
      bodies.add(request.body);
      return reply({'role': 'assistant', 'content': 'hi'});
    });
    final a = Assistant(Store(null), client: client)..providers = [cloud];
    await a.handle('remember SECRET', yes);
    await a.handle('hello', yes);
    expect(bodies.single, isNot(contains('SECRET')));
  });

  test('failure falls back, but never repeats an action', () async {
    var calls = 0;
    final client = MockClient((request) async {
      calls++;
      if (request.url.host == 'bad.example') return http.Response('', 500);
      return reply({'role': 'assistant', 'content': 'backup'});
    });
    const bad = Provider('bad', 'https://bad.example/v1', 'm', '');
    final a = Assistant(Store(null), client: client)..providers = [bad, cloud];
    expect(await a.handle('hello', yes), 'backup');
    calls = 0;
    var step = 0;
    final failing = MockClient((_) async => step++ == 0
        ? reply(call('task_add', {'title': 'once'}))
        : http.Response('', 500));
    final b = Assistant(Store(null), client: failing)..providers = [cloud, cloud];
    expect(await b.handle('add it', yes), contains('Already done'));
    expect(b.store.tasks.length, 1);
  });

  test('plain http is refused for remote services', () {
    const p = Provider('p', 'http://example.com/v1', 'm', 'key');
    expect(p.chat(MockClient((_) async => http.Response('', 200)), [], []),
        throwsA(isA<AiError>()));
  });
}
