// fdart: the one FlutterForge tool that needs the Dart analyzer.
//
// Run it from an app root, with `package:analyzer` (a direct dev dependency of
// every generated app):
//
//   dart run scripts/fdart.dart <command> [arguments]
//
// Commands:
//   l10n-refs <key> --json   Every Dart reference to the localization key
//                            <key>, resolved by the analyzer (used by
//                            `fstr.sh --rename`).
//
// Other commands (`api`, `feature-check`) are added by later steps and reuse
// the helpers below: find the app root, read the package name and l10n.yaml,
// open an AnalysisContextCollection.
//
// stdout carries only the command's result (JSON with --json); diagnostics go
// to stderr. Exit codes: 0 ok, 1 the command failed, 64 usage error.

import 'dart:convert';
import 'dart:io';

import 'package:analyzer/dart/analysis/analysis_context.dart';
import 'package:analyzer/dart/analysis/analysis_context_collection.dart';
import 'package:analyzer/dart/analysis/results.dart';
import 'package:analyzer/dart/analysis/utilities.dart';
import 'package:analyzer/dart/ast/ast.dart';
import 'package:analyzer/dart/ast/token.dart';
import 'package:analyzer/dart/ast/visitor.dart';
import 'package:analyzer/dart/element/element.dart';
import 'package:analyzer/dart/element/type.dart';
import 'package:analyzer/source/line_info.dart';
import 'package:path/path.dart' as p;

const String _usage = '''
Usage: dart run scripts/fdart.dart <command> [arguments]

Commands:
  l10n-refs <key> --json   resolved references to a localization key
  api <feature>            public contracts of a feature (what its barrel exports)
''';

Future<void> main(List<String> args) async {
  exitCode = await _run(args);
}

Future<int> _run(List<String> args) async {
  if (args.isEmpty || args.first == '--help' || args.first == '-h') {
    stderr.write(_usage);
    return args.isEmpty ? 64 : 0;
  }
  try {
    switch (args.first) {
      case 'l10n-refs':
        return await _l10nRefs(args.sublist(1));
      case 'api':
        return await _api(args.sublist(1));
      default:
        stderr.writeln('fdart: unknown command "${args.first}"');
        stderr.write(_usage);
        return 64;
    }
  } on FdartException catch (e) {
    stderr.writeln('fdart: ${e.message}');
    return 1;
  }
}

class FdartException implements Exception {
  FdartException(this.message);
  final String message;
}

// --- Shared helpers -----------------------------------------------------------

/// The folders that hold an app's Dart code, in the order they are analyzed.
const List<String> searchableFolders = <String>['lib', 'test', 'integration_test', 'test_driver'];

/// An app: its root folder and Dart package name.
class AppContext {
  AppContext._(this.root, this.packageName);

  final String root;
  final String packageName;

  /// Finds the app root by walking up from [from] to the first `pubspec.yaml`.
  factory AppContext.discover([String? from]) {
    Directory dir = Directory(p.normalize(p.absolute(from ?? '.')));
    while (true) {
      final File pubspec = File(p.join(dir.path, 'pubspec.yaml'));
      if (pubspec.existsSync()) {
        final RegExpMatch? name = RegExp(
          r'^name:\s*([A-Za-z0-9_]+)\s*$',
          multiLine: true,
        ).firstMatch(pubspec.readAsStringSync());
        if (name == null) {
          throw FdartException('${pubspec.path} has no "name:".');
        }
        return AppContext._(dir.path, name.group(1)!);
      }
      if (dir.parent.path == dir.path) {
        throw FdartException('No pubspec.yaml above ${p.absolute(from ?? '.')}.');
      }
      dir = dir.parent;
    }
  }

  String path(String relative) => p.normalize(p.join(root, relative));

  /// The folders among [candidates] that exist in the app.
  List<String> existingFolders(List<String> candidates) =>
      candidates.where((String f) => Directory(path(f)).existsSync()).toList();

  /// Opens an analysis context over the given folders (relative to the root).
  AnalysisContextCollection openCollection(List<String> folders) {
    if (!File(path('.dart_tool/package_config.json')).existsSync()) {
      throw FdartException('.dart_tool/package_config.json is missing: run `flutter pub get`.');
    }
    return AnalysisContextCollection(
      includedPaths: <String>[
        for (final String folder in folders)
          if (Directory(path(folder)).existsSync()) path(folder),
      ],
    );
  }
}

/// The top-level `key: value` pairs of `l10n.yaml` (no nesting there).
Map<String, String> readL10nYaml(String root) {
  final File file = File(p.join(root, 'l10n.yaml'));
  final Map<String, String> out = <String, String>{};
  if (!file.existsSync()) return out;
  for (final String line in file.readAsLinesSync()) {
    final RegExpMatch? m = RegExp(r'^([A-Za-z0-9_-]+):\s*(.*)$').firstMatch(line);
    if (m == null) continue;
    String value = m.group(2)!.trim();
    if (value.startsWith('"') || value.startsWith("'")) {
      final String quote = value[0];
      final int end = value.indexOf(quote, 1);
      value = end > 0 ? value.substring(1, end) : value.substring(1);
    } else {
      final int hash = value.indexOf(' #');
      if (hash >= 0) value = value.substring(0, hash).trim();
    }
    out[m.group(1)!] = value;
  }
  return out;
}

Map<String, Object?> _location(ResolvedUnitResult unit, String root, int offset) {
  final CharacterLocation location = unit.lineInfo.getLocation(offset);
  return <String, Object?>{
    'file': p.relative(unit.path, from: root).replaceAll(r'\', '/'),
    'offset': offset,
    'line': location.lineNumber,
    'col': location.columnNumber,
  };
}

// --- l10n-refs ----------------------------------------------------------------

Future<int> _l10nRefs(List<String> args) async {
  final List<String> positional = args.where((String a) => !a.startsWith('--')).toList();
  if (positional.length != 1) {
    stderr.writeln('fdart: l10n-refs takes exactly one key.');
    return 64;
  }
  final String key = positional.single;
  final AppContext app = AppContext.discover();
  final List<String> searchFolders = app.existingFolders(searchableFolders);
  final Map<String, String> l10n = readL10nYaml(app.root);

  // The target class is identified by its library URI and its name, both from
  // l10n.yaml. A class with the same name in another library never matches.
  final String outputDir = l10n['output-dir'] ?? l10n['arb-dir'] ?? 'lib/l10n';
  final String outputFile = l10n['output-localization-file'] ?? 'app_localizations.dart';
  final String outputClass = l10n['output-class'] ?? 'AppLocalizations';
  final String generatedPath = app.path(p.join(outputDir, outputFile));
  final String generatedDir = app.path(outputDir);
  // gen-l10n writes `<file>` and `<stem>_<locale>.dart` into the output folder;
  // hand-written Dart that shares the folder (output-dir == arb-dir) is searched.
  final String generatedStem = p.basenameWithoutExtension(outputFile);
  bool isGenerated(String file) =>
      p.dirname(file) == generatedDir &&
      (p.basename(file) == outputFile ||
          (p.basename(file).startsWith('${generatedStem}_') && file.endsWith('.dart')));
  final String libPrefix = '${app.path('lib')}${p.separator}';
  final String targetUri = generatedPath.startsWith(libPrefix)
      ? 'package:${app.packageName}/${p.relative(generatedPath, from: app.path('lib')).replaceAll(r'\', '/')}'
      : Uri.file(generatedPath).toString();
  if (!File(generatedPath).existsSync()) {
    throw FdartException(
      '${p.relative(generatedPath, from: app.root)} does not exist: run `flutter gen-l10n`.',
    );
  }

  final AnalysisContextCollection collection = app.openCollection(searchFolders);
  try {
    final _TargetMatcher matcher = _TargetMatcher(targetUri, outputClass);

    // The generated class must declare the key (as a getter or a method);
    // resolving the library directly also proves the class exists, whether or
    // not any code uses the key.
    final SomeLibraryElementResult library = await collection
        .contextFor(generatedPath)
        .currentSession
        .getLibraryByUri(targetUri);
    final ClassElement? targetClass =
        library is LibraryElementResult ? library.element.getClass(outputClass) : null;
    if (targetClass == null) {
      throw FdartException(
        'the generated class $outputClass was not found in $targetUri: '
        'run ./scripts/fcodegen.sh --l10n first.',
      );
    }
    if (targetClass.getGetter(key) == null && targetClass.getMethod(key) == null) {
      throw FdartException(
        '$outputClass has no getter or method "$key": the generated code is out of '
        'date with the ARB files. Run ./scripts/fcodegen.sh --l10n first.',
      );
    }
    final List<Map<String, Object?>> edits = <Map<String, Object?>>[];
    final List<Map<String, Object?>> manual = <Map<String, Object?>>[];

    for (final AnalysisContext context in collection.contexts) {
      final List<String> files = context.contextRoot
          .analyzedFiles()
          .where((String f) => f.endsWith('.dart'))
          .where((String f) => !isGenerated(f))
          .where(
            (String f) => searchFolders.any((String d) => p.isWithin(app.path(d), f)),
          )
          .toList()
        ..sort();
      for (final String file in files) {
        final SomeResolvedUnitResult result = await context.currentSession.getResolvedUnit(file);
        if (result is! ResolvedUnitResult) continue;
        final _RefVisitor visitor = _RefVisitor(key, matcher, result, app.root);
        result.unit.accept(visitor);
        edits.addAll(visitor.edits);
        manual.addAll(visitor.manual);
      }
    }

    final Map<String, Object?> output = <String, Object?>{
      'key': key,
      'target': <String, Object?>{'uri': targetUri, 'class': outputClass},
      'edits': edits,
      'manual': manual,
    };
    stdout.writeln(const JsonEncoder.withIndent('  ').convert(output));
    return 0;
  } finally {
    await collection.dispose();
  }
}

/// Decides whether an element is a member of the generated localization class,
/// or an override of it in any class that extends or implements it: the
/// generated subclasses (AppLocalizationsEn, ...) and test doubles such as
/// `class FakeL10n extends AppLocalizationsEn`.
class _TargetMatcher {
  _TargetMatcher(this.uri, this.className);

  final String uri;
  final String className;

  bool _isTargetClass(InterfaceElement e) =>
      e.name == className && e.library.uri.toString() == uri;

  bool isTargetOrSubtype(InterfaceElement e) =>
      _isTargetClass(e) || e.allSupertypes.any((InterfaceType t) => _isTargetClass(t.element));

  bool isTargetMember(Element? element) {
    if (element == null) return false;
    final Element? owner = element.baseElement.enclosingElement;
    return owner is InterfaceElement && isTargetOrSubtype(owner);
  }
}

class _RefVisitor extends RecursiveAstVisitor<void> {
  _RefVisitor(this.key, this.matcher, this.unit, this.root);

  final String key;
  final _TargetMatcher matcher;
  final ResolvedUnitResult unit;
  final String root;

  final List<Map<String, Object?>> edits = <Map<String, Object?>>[];
  final List<Map<String, Object?>> manual = <Map<String, Object?>>[];

  @override
  void visitSimpleIdentifier(SimpleIdentifier node) {
    if (node.name == key && !node.inDeclarationContext()) {
      final Element? element = node.element;
      if (matcher.isTargetMember(element)) {
        edits.add(<String, Object?>{
          ..._location(unit, root, node.offset),
          'length': node.length,
        });
      } else if (element == null && _isMemberAccess(node)) {
        manual.add(<String, Object?>{
          ..._location(unit, root, node.offset),
          'kind': 'dynamic-receiver',
          'text': _lineText(node.offset),
        });
      }
    }
    super.visitSimpleIdentifier(node);
  }

  /// `@override String get key => ...` / `String key(int n) => ...` in a class
  /// that extends or implements the localization class (a test double).
  @override
  void visitMethodDeclaration(MethodDeclaration node) {
    if (node.name.lexeme == key && matcher.isTargetMember(node.declaredFragment?.element)) {
      _addToken(node.name);
    }
    super.visitMethodDeclaration(node);
  }

  /// `final String key = ...;` in such a class.
  @override
  void visitVariableDeclaration(VariableDeclaration node) {
    if (node.name.lexeme == key && matcher.isTargetMember(node.declaredFragment?.element)) {
      _addToken(node.name);
    }
    super.visitVariableDeclaration(node);
  }

  void _addToken(Token name) {
    edits.add(<String, Object?>{
      ..._location(unit, root, name.offset),
      'length': name.length,
    });
  }

  @override
  void visitSimpleStringLiteral(SimpleStringLiteral node) {
    if (node.value == key) {
      manual.add(<String, Object?>{
        ..._location(unit, root, node.offset),
        'kind': 'string-literal',
        'text': _lineText(node.offset),
      });
    }
    super.visitSimpleStringLiteral(node);
  }

  /// `x.key` / `x.key(...)`, whatever the receiver. Only called for an
  /// identifier the analyzer could not resolve, so the receiver is `dynamic`,
  /// unresolved, or a type that lacks the member.
  bool _isMemberAccess(SimpleIdentifier node) {
    final AstNode? parent = node.parent;
    if (parent is PrefixedIdentifier) return parent.identifier == node;
    if (parent is PropertyAccess) return parent.propertyName == node;
    if (parent is MethodInvocation) return parent.methodName == node && parent.realTarget != null;
    return false;
  }

  String _lineText(int offset) {
    final int line = unit.lineInfo.getLocation(offset).lineNumber;
    final int start = unit.lineInfo.getOffsetOfLine(line - 1);
    final int end = line < unit.lineInfo.lineCount
        ? unit.lineInfo.getOffsetOfLine(line)
        : unit.content.length;
    return unit.content.substring(start, end).trim();
  }
}

// ---- api ----------------------------------------------------------------------
//
// `api <feature>`: the public contracts of a feature, i.e. what its barrel
// `lib/features/<f>/<f>.dart` exports (transitively, honouring show/hide).
// Works on the unresolved AST (parseString): fast, no analysis context.

/// A feature's barrel, followed through its exports. [chains] holds, per file,
/// every combinator path it was reached by; a name is public if any path lets it
/// through.
class _ApiFile {
  _ApiFile(this.path);

  final String path;
  final List<List<Combinator>> chains = <List<Combinator>>[];

  bool allows(String name) => chains.any(
    (List<Combinator> chain) => chain.every((Combinator c) {
      if (c is ShowCombinator) return c.shownNames.any((SimpleIdentifier n) => n.name == name);
      if (c is HideCombinator) return !c.hiddenNames.any((SimpleIdentifier n) => n.name == name);
      return true;
    }),
  );
}

Future<int> _api(List<String> args) async {
  final List<String> positional = args.where((String a) => !a.startsWith('--')).toList();
  if (positional.length != 1) {
    stderr.writeln('fdart: api takes exactly one feature name.');
    return 64;
  }
  final String feature = positional.single;
  final AppContext app = AppContext.discover();
  final Directory featuresDir = Directory(app.path('lib/features'));
  final List<String> known = featuresDir.existsSync()
      ? (featuresDir.listSync().whereType<Directory>().map((Directory d) => p.basename(d.path)).toList()
          ..sort())
      : <String>[];
  if (!known.contains(feature)) {
    stderr.writeln("fdart: unknown feature '$feature'. Features: ${known.join(' ')}");
    return 2;
  }
  final String barrel = app.path('lib/features/$feature/$feature.dart');
  if (!File(barrel).existsSync()) {
    stdout.writeln('no barrel: nothing in $feature is public outside the feature');
    return 0;
  }

  final Map<String, _ApiFile> files = <String, _ApiFile>{};
  final List<String> notes = <String>[];
  void collect(String path, List<Combinator> chain, List<String> stack) {
    if (stack.contains(path)) return; // a cycle of exports ends here
    final _ApiFile entry = files.putIfAbsent(path, () => _ApiFile(path));
    final String signature = chain.map((Combinator c) => c.toSource()).join(',');
    if (entry.chains.any(
      (List<Combinator> c) => c.map((Combinator x) => x.toSource()).join(',') == signature,
    )) {
      return;
    }
    entry.chains.add(chain);
    final CompilationUnit? unit = _parseApiFile(path);
    if (unit == null) return;
    for (final Directive d in unit.directives) {
      if (d is! ExportDirective) continue;
      final String? target = _resolveExport(d.uri.stringValue, path, app);
      if (target == null) continue;
      if (!File(target).existsSync()) {
        notes.add('// ${p.relative(path, from: app.root)}: export ${d.uri.stringValue} not found');
        continue;
      }
      collect(target, <Combinator>[...chain, ...d.combinators], <String>[...stack, path]);
    }
  }

  collect(barrel, <Combinator>[], <String>[]);

  final List<String> blocks = <String>[];
  int shown = 0;
  final List<String> paths = files.keys.where((String f) => f != barrel).toList()..sort();
  for (final String path in paths) {
    final String rel = p.relative(path, from: app.root).replaceAll(r'\', '/');
    if (_isApiGenerated(path) || path.endsWith('_module.dart')) continue;
    final CompilationUnit? unit = _parseApiFile(path);
    if (unit == null) {
      shown++;
      blocks.add('// $rel\n// could not be parsed: skipped');
      continue;
    }
    final List<String> declarations = _apiDeclarations(unit, files[path]!);
    if (declarations.isEmpty) continue;
    shown++;
    blocks.add('// $rel\n${declarations.join('\n\n')}');
  }

  stdout.writeln('$feature — public API ($shown files via $feature.dart)');
  for (final String block in blocks) {
    stdout.writeln('');
    stdout.writeln(block);
  }
  for (final String note in notes.toSet()) {
    stdout.writeln('');
    stdout.writeln(note);
  }
  return 0;
}

bool _isApiGenerated(String path) =>
    path.endsWith('.g.dart') || path.endsWith('.freezed.dart') || path.contains('/generated/');

/// Parses [path]; null when it has syntax errors.
CompilationUnit? _parseApiFile(String path) {
  try {
    final ParseStringResult result = parseString(
      content: File(path).readAsStringSync(),
      path: path,
      throwIfDiagnostics: false,
    );
    if (result.errors.isEmpty) return result.unit;
  } on Object {
    // Falls through: reported as unparsable.
  }
  return null;
}

String? _resolveExport(String? uri, String fromFile, AppContext app) {
  if (uri == null || uri.startsWith('dart:')) return null;
  final String prefix = 'package:${app.packageName}/';
  if (uri.startsWith(prefix)) return app.path('lib/${uri.substring(prefix.length)}');
  if (uri.contains(':')) return null;
  return p.normalize(p.join(p.dirname(fromFile), uri));
}

bool _isVisibleForTesting(List<Annotation> metadata) =>
    metadata.any((Annotation a) => a.name.name == 'visibleForTesting');

bool _isModuleFunction(String name) =>
    RegExp(r'^register\w+Feature$').hasMatch(name) || RegExp(r'^\w+Routes$').hasMatch(name);

String _joinApi(Iterable<String?> parts) =>
    parts.where((String? s) => s != null && s.isNotEmpty).join(' ');

List<String> _apiDeclarations(CompilationUnit unit, _ApiFile file) {
  final List<String> out = <String>[];
  for (final CompilationUnitMember member in unit.declarations) {
    if (member is ClassDeclaration) {
      final String name = member.namePart.typeName.lexeme;
      if (name.startsWith('_') || !file.allows(name) || _isVisibleForTesting(member.metadata)) {
        continue;
      }
      out.add(_apiClass(member));
    } else if (member is EnumDeclaration) {
      final String name = member.namePart.typeName.lexeme;
      if (name.startsWith('_') || !file.allows(name) || _isVisibleForTesting(member.metadata)) {
        continue;
      }
      final String values = member.body.constants
          .map((EnumConstantDeclaration c) => c.name.lexeme)
          .where((String v) => !v.startsWith('_'))
          .join(', ');
      out.add('enum $name { $values }');
    } else if (member is FunctionDeclaration) {
      final String name = member.name.lexeme;
      if (name.startsWith('_') ||
          !file.allows(name) ||
          _isVisibleForTesting(member.metadata) ||
          _isModuleFunction(name)) {
        continue;
      }
      out.add(
        '${_apiSignature(member.returnType, member.isGetter ? 'get' : (member.isSetter ? 'set' : null), name, member.functionExpression.typeParameters, member.functionExpression.parameters)};',
      );
    }
  }
  return out;
}

String _apiSignature(
  TypeAnnotation? returnType,
  String? kind,
  String name,
  TypeParameterList? typeParameters,
  FormalParameterList? parameters,
) {
  final String head = _joinApi(<String?>[returnType?.toSource(), kind]);
  final String params = parameters == null ? '' : parameters.toSource();
  return '${head.isEmpty ? '' : '$head '}$name${typeParameters?.toSource() ?? ''}$params';
}

String _apiClass(ClassDeclaration node) {
  final String className = node.namePart.typeName.lexeme;
  final bool freezed = node.metadata.any(
    (Annotation a) => a.name.name == 'freezed' || a.name.name == 'Freezed',
  );
  final String withClause = node.withClause == null
      ? ''
      : node.withClause!.mixinTypes
            .where((NamedType t) => !t.name.lexeme.startsWith('_'))
            .map((NamedType t) => t.toSource())
            .join(', ');
  final String header = _joinApi(<String?>[
    node.abstractKeyword == null ? null : 'abstract',
    node.baseKeyword == null ? null : 'base',
    node.interfaceKeyword == null ? null : 'interface',
    node.finalKeyword == null ? null : 'final',
    node.sealedKeyword == null ? null : 'sealed',
    node.mixinKeyword == null ? null : 'mixin',
    'class',
    '$className${node.namePart.typeParameters?.toSource() ?? ''}',
    node.extendsClause?.toSource(),
    withClause.isEmpty ? null : 'with $withClause',
    node.implementsClause?.toSource(),
  ]);

  final List<String> lines = <String>[];
  for (final ClassMember m in node.body.members) {
    if (_isVisibleForTesting(m.metadata)) continue;
    if (m is FieldDeclaration) {
      final String keyword = _joinApi(<String?>[
        m.fields.lateKeyword == null ? null : 'late',
        m.fields.isFinal ? 'final' : (m.fields.isConst ? 'const' : null),
      ]);
      final String type = m.fields.type?.toSource() ?? (keyword.isEmpty ? 'var' : '');
      for (final VariableDeclaration v in m.fields.variables) {
        if (v.name.lexeme.startsWith('_')) continue;
        lines.add('${_joinApi(<String?>[m.isStatic ? 'static' : null, keyword, type, v.name.lexeme])};');
      }
    } else if (m is ConstructorDeclaration) {
      final String? ctorName = m.name?.lexeme;
      if (ctorName != null && ctorName.startsWith('_')) continue;
      if (freezed && m.factoryKeyword != null && m.redirectedConstructor != null) {
        // Freezed: the unnamed redirecting factory declares the fields; named
        // ones are union cases (not shown in the MVP).
        if (ctorName == null) {
          for (final FormalParameter param in m.parameters.parameters) {
            final String? fieldName = param.name?.lexeme;
            if (fieldName == null) continue;
            final String type = param.type?.toSource() ?? 'dynamic';
            lines.add('final $type $fieldName;');
          }
        }
        continue;
      }
      lines.add(
        '${_joinApi(<String?>[m.constKeyword == null ? null : 'const', m.factoryKeyword == null ? null : 'factory'])}'
        '${m.constKeyword != null || m.factoryKeyword != null ? ' ' : ''}'
        '$className${ctorName == null ? '' : '.$ctorName'}${m.parameters.toSource()};',
      );
    } else if (m is MethodDeclaration) {
      final String name = m.name.lexeme;
      if (name.startsWith('_')) continue;
      if (name == 'toString' || name == '==' || name == 'hashCode') continue;
      final String kind = m.isGetter ? 'get' : (m.isSetter ? 'set' : (m.isOperator ? 'operator' : ''));
      final String head = _joinApi(<String?>[
        m.isStatic ? 'static' : null,
        m.returnType?.toSource(),
        kind.isEmpty ? null : kind,
      ]);
      lines.add(
        '${head.isEmpty ? '' : '$head '}$name${m.typeParameters?.toSource() ?? ''}'
        '${m.parameters?.toSource() ?? ''};',
      );
    }
  }
  final String tag = freezed ? '  // freezed' : '';
  if (lines.isEmpty) return '$header {}$tag';
  return '$header {$tag\n${lines.map((String l) => '  $l').join('\n')}\n}';
}
