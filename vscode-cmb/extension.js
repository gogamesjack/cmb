const vscode = require('vscode');
const cp = require('child_process');
const path = require('path');
const catalog = require('./catalog/bedrock-1.21-starter.json');

const keywords = ['preload', 'first', 'last', 'int2', 'true', 'false', 'if', 'unless', 'and', 'as', 'at', 'asat', 'self', 'ON', 'OFF', 'TOGGLE', 'R:', 'A:', 'U:', 'C:', 'I:'];

function symbols(document) {
    const source = document.getText();
    const found = new Map();
    const patterns = [
        /^\s*([A-Z][A-Z_0-9]*)\s*=/gm,
        /^\s*([A-Z][A-Z_0-9]*)(?:\s+[A-Z][A-Z_0-9]*)+\s*=/gm,
        /^\s*([a-z][A-Za-z_0-9]*)\s*:\s*int\d+/gm,
        /^\s*([A-Za-z_][A-Za-z_0-9]*)\s*\{/gm,
        /\b\d+\s*:\s*([A-Za-z_][A-Za-z_0-9]*)/gm
    ];
    for (const pattern of patterns) {
        for (const match of source.matchAll(pattern)) {
            const offset = match.index + match[0].indexOf(match[1]);
            found.set(match[1], document.positionAt(offset));
        }
    }
    return found;
}

function runCheck(document, collection) {
    const version = document.version;
    const python = vscode.workspace.getConfiguration('cmb').get('pythonPath', 'python3');
    const cwd = vscode.workspace.getWorkspaceFolder(document.uri)?.uri.fsPath || path.dirname(document.uri.fsPath);
    const child = cp.spawn(python, ['-m', 'cmb', '--check', '--json', '-'], {cwd});
    let stdout = '';
    child.stdout.on('data', data => stdout += data);
    child.stdin.end(document.getText());
    child.on('error', error => collection.set(document.uri, [new vscode.Diagnostic(new vscode.Range(0, 0, 0, 1), error.message, vscode.DiagnosticSeverity.Error)]));
    child.on('close', () => {
        if (document.version !== version) return;
        let result;
        try { result = JSON.parse(stdout.trim()); } catch { return; }
        const diagnostics = (result.diagnostics || []).map(item => new vscode.Diagnostic(
            new vscode.Range(Math.max(0, item.line - 1), Math.max(0, item.column - 1), Math.max(0, item.line - 1), Math.max(1, item.column)),
            item.message, vscode.DiagnosticSeverity.Error));
        collection.set(document.uri, diagnostics);
    });
}

function activate(context) {
    const diagnostics = vscode.languages.createDiagnosticCollection('cmb');
    const timers = new Map();
    context.subscriptions.push(diagnostics);
    const check = document => {
        if (document.languageId !== 'cmb') return;
        const key = document.uri.toString();
        clearTimeout(timers.get(key));
        timers.set(key, setTimeout(() => runCheck(document, diagnostics), 200));
    };
    context.subscriptions.push(vscode.workspace.onDidOpenTextDocument(check));
    context.subscriptions.push(vscode.workspace.onDidSaveTextDocument(check));
    context.subscriptions.push(vscode.workspace.onDidChangeTextDocument(event => check(event.document)));
    vscode.workspace.textDocuments.forEach(check);

    context.subscriptions.push(vscode.languages.registerCompletionItemProvider('cmb', {
        provideCompletionItems(document, position) {
            const before = document.lineAt(position).text.slice(0, position.character);
            const result = [];
            for (const word of keywords) result.push(new vscode.CompletionItem(word, vscode.CompletionItemKind.Keyword));
            for (const name of symbols(document).keys()) result.push(new vscode.CompletionItem(name, vscode.CompletionItemKind.Variable));
            for (const match of document.getText().matchAll(/^\s*([A-Z][A-Z_0-9]*)(\s+[A-Z][A-Z_0-9]*(?:\s+[A-Z][A-Z_0-9]*)*)\s*=/gm)) {
                const item = new vscode.CompletionItem(match[1], vscode.CompletionItemKind.Function);
                item.detail = match[1] + match[2];
                result.push(item);
            }
            for (const [name, entry] of Object.entries(catalog.commands)) {
                const item = new vscode.CompletionItem(name, vscode.CompletionItemKind.Function);
                item.detail = entry.signature;
                result.push(item);
            }
            if (/\bparticle\s+\S*$/.test(before)) {
                for (const name of catalog.particles) result.push(new vscode.CompletionItem(name, vscode.CompletionItemKind.EnumMember));
            }
            return result;
        }
    }, ':', ' '));

    context.subscriptions.push(vscode.languages.registerSignatureHelpProvider('cmb', {
        provideSignatureHelp(document, position) {
            const before = document.lineAt(position).text.slice(0, position.character);
            const name = Object.keys(catalog.commands).find(command => new RegExp('\\b' + command + '\\s+').test(before));
            if (!name) return null;
            const help = new vscode.SignatureHelp();
            const entry = catalog.commands[name];
            help.signatures = [new vscode.SignatureInformation(entry.signature, entry.detail)];
            help.activeSignature = 0;
            help.activeParameter = 0;
            return help;
        }
    }, ' ', ','));

    context.subscriptions.push(vscode.languages.registerDefinitionProvider('cmb', {
        provideDefinition(document, position) {
            const range = document.getWordRangeAtPosition(position);
            if (!range) return null;
            const name = document.getText(range);
            const target = symbols(document).get(name);
            return target ? new vscode.Location(document.uri, target) : null;
        }
    }));
}

module.exports = {activate};
