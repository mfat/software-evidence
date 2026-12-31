// The compiler sees one virtual file and pinned declarations. No tsconfig,
// module resolution on disk, plugins, emit, or imports from the analyzed tree.
'use strict';
const fs = require('node:fs');
const ts = require('./node_modules/typescript');
const declarations = './node_modules/@types/node/';
const {source, ext} = JSON.parse(fs.readFileSync(0, 'utf8'));
const name = '/source' + ext;
const files = new Map([[name, source]]);
for (const part of ['fs', 'fs/promises', 'child_process', 'http', 'https', 'net']) {
  files.set('/' + part + '.d.ts', fs.readFileSync(declarations + part + '.d.ts', 'utf8'));
}
const host = {
  fileExists: file => files.has(file),
  readFile: file => files.get(file),
  getSourceFile: (file, version) => files.has(file)
    ? ts.createSourceFile(file, files.get(file), version, true) : undefined,
  getDefaultLibFileName: () => '/none.d.ts',
  writeFile: () => { throw Error('emit disabled'); },
  getCurrentDirectory: () => '/',
  getCanonicalFileName: file => file,
  useCaseSensitiveFileNames: () => true,
  getNewLine: () => '\n',
};
const options = {noLib:true, types:[], noResolve:true, noEmit:true,
  target:ts.ScriptTarget.Latest, module:ts.ModuleKind.ESNext, skipLibCheck:true};
const program = ts.createProgram([...files.keys()], options, host);
const file = program.getSourceFile(name);
const clean = program.getSyntacticDiagnostics(file).length === 0;
const calls = [];
if (clean) {
  const checker = program.getTypeChecker();
  // A contextual property can have several concrete implementations.
  // Record a candidate only if every observed initializer agrees.
  const providers = new Map();
  function api(decl) {
    const path = decl?.getSourceFile().fileName;
    if (path && path !== name && files.has(path) && decl.name && ts.isIdentifier(decl.name)) {
      return path.slice(1,-5).replace('/','.') + '.' + decl.name.text;
    }
  }
  function collect(n) {
    if (ts.isObjectLiteralExpression(n)) {
      const expected = checker.getContextualType(n);
      for (const prop of n.properties) {
        if (!expected || !prop.name || !ts.isIdentifier(prop.name)) continue;
        const key = expected.getProperty(prop.name.text);
        if (!key || key.declarations?.length !== 1) continue;
        let symbol = ts.isShorthandPropertyAssignment(prop)
          ? checker.getShorthandAssignmentValueSymbol(prop)
          : ts.isPropertyAssignment(prop) ? checker.getSymbolAtLocation(prop.initializer) : undefined;
        if (symbol && (symbol.flags & ts.SymbolFlags.Alias)) symbol = checker.getAliasedSymbol(symbol);
        const binding = api(symbol?.valueDeclaration);
        if (!providers.has(key)) providers.set(key,new Set());
        providers.get(key).add(binding);
      }
    }
    ts.forEachChild(n, collect);
  }
  collect(file);
  function visit(n) {
    if (ts.isCallExpression(n)) {
      const decl = checker.getResolvedSignature(n)?.declaration;
      const direct = api(decl);
      const symbol = ts.isPropertyAccessExpression(n.expression)
        ? checker.getSymbolAtLocation(n.expression.name) : undefined;
      const candidates = providers.get(symbol);
      const target = direct || (candidates?.size === 1 && [...candidates][0]);
      if (target) {
        const {line, character} = file.getLineAndCharacterOfPosition(n.getStart(file));
        const start = file.getPositionOfLineAndCharacter(line, 0);
        const byte = Buffer.byteLength(source.slice(start, start + character));
        calls.push([line,byte,target,direct ? 'signature' : 'possible provider']);
      }
    }
    ts.forEachChild(n,visit);
  }
  visit(file);
}
process.stdout.write(JSON.stringify({clean,calls}));
