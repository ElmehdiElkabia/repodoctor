// A minimal stand-in for the VS Code API surface the extension uses.

type Listener = (value: never) => unknown;

export const state = {
  folders: [] as WorkspaceFolder[],
  trusted: true,
  settings: new Map<string, { globalValue?: unknown; workspaceValue?: unknown }>(),
  defaults: new Map<string, unknown>([
    ["executable", "repodoctor"],
    ["timeoutSeconds", 60],
    ["scanOnStartup", true],
    ["scanOnSave", true],
  ]),
  messages: [] as { level: string; text: string }[],
  documents: [] as { language: string; content: string }[],
  commands: new Map<string, (...args: unknown[]) => unknown>(),
  listeners: new Map<string, Listener[]>(),
  pick: undefined as WorkspaceFolder | undefined,
  collections: [] as DiagnosticCollection[],
  outputs: [] as OutputChannel[],
  statusItems: [] as StatusBarItem[],
};

export function reset(): void {
  state.folders = [];
  state.trusted = true;
  state.settings.clear();
  state.messages = [];
  state.documents = [];
  state.commands.clear();
  state.listeners.clear();
  state.pick = undefined;
  state.collections = [];
  state.outputs = [];
  state.statusItems = [];
}

export function fire(event: string, value: unknown): void {
  for (const listener of state.listeners.get(event) ?? []) listener(value as never);
}

export class Uri {
  private constructor(readonly fsPath: string) {}
  static file(path: string): Uri {
    return new Uri(path);
  }
  toString(): string {
    return `file://${this.fsPath}`;
  }
}

export interface WorkspaceFolder {
  uri: Uri;
  name: string;
  index: number;
}

export class Position {
  constructor(
    readonly line: number,
    readonly character: number,
  ) {}
}

export class Range {
  readonly start: Position;
  readonly end: Position;
  constructor(startLine: number, startCharacter: number, endLine: number, endCharacter: number) {
    this.start = new Position(startLine, startCharacter);
    this.end = new Position(endLine, endCharacter);
  }
}

export enum DiagnosticSeverity {
  Error = 0,
  Warning = 1,
}

export enum StatusBarAlignment {
  Left = 1,
}

export class Diagnostic {
  source?: string;
  code?: string;
  constructor(
    readonly range: Range,
    readonly message: string,
    readonly severity: DiagnosticSeverity,
  ) {}
}

export class DiagnosticCollection {
  readonly entries = new Map<string, Diagnostic[]>();
  set(uri: Uri, items: Diagnostic[]): void {
    this.entries.set(uri.toString(), items);
  }
  delete(uri: Uri): void {
    this.entries.delete(uri.toString());
  }
  clear(): void {
    this.entries.clear();
  }
  dispose(): void {
    this.entries.clear();
  }
}

export class OutputChannel {
  readonly lines: string[] = [];
  shown = false;
  appendLine(line: string): void {
    this.lines.push(line);
  }
  show(): void {
    this.shown = true;
  }
  dispose(): void {}
}

export class StatusBarItem {
  text = "";
  tooltip = "";
  command = "";
  name = "";
  visible = false;
  show(): void {
    this.visible = true;
  }
  hide(): void {
    this.visible = false;
  }
  dispose(): void {}
}

const disposable = { dispose(): void {} };

function listen(event: string) {
  return (listener: Listener) => {
    state.listeners.set(event, [...(state.listeners.get(event) ?? []), listener]);
    return disposable;
  };
}

export const languages = {
  createDiagnosticCollection(): DiagnosticCollection {
    const collection = new DiagnosticCollection();
    state.collections.push(collection);
    return collection;
  },
};

function message(level: string) {
  return async (text: string) => {
    state.messages.push({ level, text });
    return undefined;
  };
}

export const window = {
  createOutputChannel(): OutputChannel {
    const channel = new OutputChannel();
    state.outputs.push(channel);
    return channel;
  },
  createStatusBarItem(): StatusBarItem {
    const item = new StatusBarItem();
    state.statusItems.push(item);
    return item;
  },
  showErrorMessage: message("error"),
  showWarningMessage: message("warning"),
  showInformationMessage: message("information"),
  async showWorkspaceFolderPick(): Promise<WorkspaceFolder | undefined> {
    return state.pick;
  },
  async showTextDocument(document: unknown): Promise<unknown> {
    return document;
  },
};

export const workspace = {
  get workspaceFolders(): WorkspaceFolder[] {
    return state.folders;
  },
  get isTrusted(): boolean {
    return state.trusted;
  },
  getConfiguration() {
    return {
      get<T>(key: string, fallback: T): T {
        const setting = state.settings.get(key);
        return (setting?.workspaceValue ?? setting?.globalValue ?? fallback) as T;
      },
      inspect<T>(key: string) {
        return { ...state.settings.get(key), defaultValue: state.defaults.get(key) } as {
          globalValue?: T;
          workspaceValue?: T;
          defaultValue?: T;
        };
      },
    };
  },
  getWorkspaceFolder(uri: Uri): WorkspaceFolder | undefined {
    return state.folders.find((folder) => uri.fsPath.startsWith(`${folder.uri.fsPath}/`));
  },
  async openTextDocument(options: { language: string; content: string }) {
    state.documents.push(options);
    return options;
  },
  onDidSaveTextDocument: listen("save"),
  onDidGrantWorkspaceTrust: listen("trust"),
  onDidChangeWorkspaceFolders: listen("folders"),
};

export const commands = {
  registerCommand(name: string, handler: (...args: unknown[]) => unknown) {
    state.commands.set(name, handler);
    return disposable;
  },
};
