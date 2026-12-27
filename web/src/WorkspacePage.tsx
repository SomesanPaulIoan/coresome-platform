import { Activity as WorkProgress } from "./Activity";
import React, {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState
} from "react";
import { FitAddon } from "@xterm/addon-fit";
import { Terminal } from "@xterm/xterm";
import "@xterm/xterm/css/xterm.css";
import {
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  ArrowUpDown,
  Check,
  Clipboard,
  Copy,
  Download,
  File,
  FilePlus2,
  Folder,
  FolderInput,
  FolderPlus,
  FolderTree,
  Maximize2,
  Minimize2,
  Plus,
  RefreshCw,
  RotateCw,
  Search,
  Square,
  TerminalSquare,
  Trash2,
  Upload,
  X
} from "lucide-react";
import { formatBytes } from "./api";
import { Button, Modal, Notice, ThemeToggle } from "./components";

type WorkspaceTool = "terminal" | "files";

type FileEntry = {
  name: string;
  display_name: string;
  path: string;
  type: "file" | "directory" | "symlink" | "other";
  size: number;
  modified_at: number;
  created_at: number;
  mode: number;
  unavailable: boolean;
};

type Storage = {
  total_bytes: number;
  free_bytes: number;
  used_bytes: number;
  reserved_bytes: number;
  block_size: number;
};

type ListResponse = {
  path: string;
  entries: FileEntry[];
  truncated: boolean;
  storage: Storage;
};

type UploadTask = {
  id: string;
  name: string;
  size: number;
  since: number;
  progress: number;
  state: "queued" | "uploading" | "complete" | "error" | "cancelled";
  error: string;
  controller: AbortController;
};

type DownloadTask = {
  id: string;
  name: string;
  size: number;
  since: number;
  progress: number;
  state: "handed-off" | "downloading" | "complete" | "error" | "cancelled";
  error: string;
};

const CHUNK_FALLBACK = 8 * 1024 * 1024;
const CHECKSUM_LIMIT = 64 * 1024 * 1024;
const DOWNLOAD_CHUNK = 8 * 1024 * 1024;

function workspacePath(): { deploymentId: string; tool: WorkspaceTool } {
  const match = window.location.pathname.match(
    /^\/w\/([A-Za-z0-9_-]{6,120})\/(terminal|files)/
  );
  if (!match) {
    return { deploymentId: "", tool: "terminal" };
  }
  return {
    deploymentId: decodeURIComponent(match[1]),
    tool: match[2] as WorkspaceTool
  };
}

async function workspaceRequest<T>(
  path: string,
  options: RequestInit & { csrf?: string } = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.csrf) headers.set("X-Coresome-CSRF", options.csrf);
  let response: Response;
  try {
    response = await fetch(path, {
      ...options,
      headers,
      credentials: "same-origin"
    });
  } catch {
    throw new Error(
      "The browser workspace gateway could not be reached. Check your Internet connection."
    );
  }
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      payload?.message ||
        (response.status === 401 || response.status === 403
          ? "Workspace access expired. Return to Coresome and open the tool again."
          : "The workspace request could not be completed.")
    );
  }
  return payload as T;
}

function randomHex32(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (value) => value.toString(16).padStart(2, "0")).join(
    ""
  );
}

function sleep(milliseconds: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, milliseconds));
}

export function WorkspacePage() {
  const { deploymentId, tool } = workspacePath();
  if (!deploymentId) {
    return <WorkspaceUnavailable message="This workspace address is invalid." />;
  }
  if (tool === "terminal") {
    return <TerminalWorkspace deploymentId={deploymentId} />;
  }
  return <FileManager deploymentId={deploymentId} />;
}

function WorkspaceUnavailable({ message }: { message: string }) {
  return (
    <main className="workspace-page">
      <Notice tone="danger" title="Workspace unavailable">
        {message}
      </Notice>
    </main>
  );
}

type TerminalTab = {
  id: string;
  label: string;
};

function TerminalWorkspace({ deploymentId }: { deploymentId: string }) {
  const embedded = window.name.startsWith("coresome-dock-");
  const [tabs, setTabs] = useState<TerminalTab[]>([
    { id: "terminal-1", label: "Terminal 1" }
  ]);
  const [activeId, setActiveId] = useState("terminal-1");
  const [fullscreen, setFullscreen] = useState(false);
  const counter = useRef(1);

  useEffect(() => {
    const update = () => setFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener("fullscreenchange", update);
    return () => document.removeEventListener("fullscreenchange", update);
  }, []);

  function addTerminal() {
    counter.current += 1;
    const id = `terminal-${counter.current}`;
    setTabs((current) => [
      ...current,
      { id, label: `Terminal ${counter.current}` }
    ]);
    setActiveId(id);
  }

  function closeTerminal(id: string) {
    setTabs((current) => {
      if (current.length === 1) return current;
      const index = current.findIndex((tab) => tab.id === id);
      const next = current.filter((tab) => tab.id !== id);
      if (activeId === id) {
        setActiveId(next[Math.max(0, index - 1)]?.id ?? next[0].id);
      }
      return next;
    });
  }

  async function toggleFullscreen() {
    if (document.fullscreenElement) {
      await document.exitFullscreen().catch(() => undefined);
    } else {
      await document.documentElement.requestFullscreen().catch(() => undefined);
    }
  }

  useEffect(() => {
    const shortcuts = (event: KeyboardEvent) => {
      if (!event.ctrlKey || !event.shiftKey || event.altKey) return;
      if (event.code === "KeyT") {
        event.preventDefault();
        addTerminal();
      } else if (event.code === "KeyW" && tabs.length > 1) {
        event.preventDefault();
        closeTerminal(activeId);
      }
    };
    window.addEventListener("keydown", shortcuts);
    return () => window.removeEventListener("keydown", shortcuts);
  });

  return (
    <main className={`workspace-page terminal-workspace ${embedded ? "workspace-embedded" : ""}`}>
      <header className="workspace-header">
        <div>
          <span className="brand-symbol" role="img" aria-label="Coresome — Web Terminal" />
          <h1>Web Terminal</h1>
        </div>
        <div className="workspace-header-actions">
          {!embedded && <ThemeToggle />}
          <Button variant="secondary" size="sm" onClick={addTerminal}>
            <Plus size={15} /> New terminal
          </Button>
          <Button variant="quiet" size="sm" onClick={toggleFullscreen}>
            {fullscreen ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
            {fullscreen ? "Exit fullscreen" : "Fullscreen"}
          </Button>
        </div>
      </header>
      <section className="terminal-shell" aria-label="Terminal tabs">
        <div className="terminal-tabs" role="tablist">
          {tabs.map((tab) => (
            <div
              key={tab.id}
              className={`terminal-tab ${activeId === tab.id ? "active" : ""}`}
            >
              <button
                type="button"
                role="tab"
                aria-selected={activeId === tab.id}
                tabIndex={activeId === tab.id ? 0 : -1}
                onKeyDown={(event) => {
                  const i = tabs.indexOf(tab);
                  const index = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[event.key];
                  if (index === undefined) return;
                  event.preventDefault();
                  const next = (index + tabs.length) % tabs.length;
                  setActiveId(tabs[next].id);
                  event.currentTarget.closest('[role="tablist"]')?.querySelectorAll<HTMLButtonElement>('[role="tab"]')[next]?.focus();
                }}
                onClick={() => setActiveId(tab.id)}
              >
                <TerminalSquare size={14} /> {tab.label}
              </button>
              {tabs.length > 1 && (
                <button
                  type="button"
                  className="terminal-tab-close"
                  aria-label={`Close ${tab.label}`}
                  onClick={() => closeTerminal(tab.id)}
                >
                  <X size={13} />
                </button>
              )}
            </div>
          ))}
        </div>
        <div className="terminal-panes">
          {tabs.map((tab) => (
            <TerminalPane
              key={tab.id}
              deploymentId={deploymentId}
              active={activeId === tab.id}
            />
          ))}
        </div>
      </section>
      <p className="workspace-footnote">
        Use <code>Ctrl+C</code>, <code>Ctrl+D</code>, and <code>Ctrl+Z</code>{" "}
        normally. Copy uses <code>Ctrl+Shift+C</code>; paste uses{" "}
        <code>Ctrl+Shift+V</code> or the toolbar.
      </p>
    </main>
  );
}

function TerminalPane({
  deploymentId,
  active
}: {
  deploymentId: string;
  active: boolean;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const terminalRef = useRef<Terminal | null>(null);
  const fitRef = useRef<FitAddon | null>(null);
  const socketRef = useRef<WebSocket | null>(null);
  const reconnectRef = useRef<() => void>(() => undefined);
  const outputBudget = useRef(0);
  const [connection, setConnection] = useState<
    "connecting" | "connected" | "disconnected" | "failed"
  >("connecting");
  const [message, setMessage] = useState("Starting a secure shell session…");

  const sendResize = useCallback(() => {
    const terminal = terminalRef.current;
    const socket = socketRef.current;
    if (
      terminal &&
      socket &&
      socket.readyState === WebSocket.OPEN
    ) {
      socket.send(
        JSON.stringify({ type: "resize", cols: terminal.cols, rows: terminal.rows })
      );
    }
  }, []);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const terminal = new Terminal({
      cursorBlink: true,
      cursorStyle: "block",
      fontFamily:
        '"IBM Plex Mono", "SFMono-Regular", Consolas, "Liberation Mono", monospace',
      fontSize: 14,
      lineHeight: 1.2,
      scrollback: 6000,
      allowProposedApi: false,
      convertEol: false,
      rightClickSelectsWord: true,
      theme: {
        background: "#080b11",
        foreground: "#e8ecf6",
        cursor: "#79b5ff",
        selectionBackground: "rgba(58, 135, 255, 0.38)",
        black: "#0b0f17",
        red: "#f07178",
        green: "#8bd49c",
        yellow: "#e6c467",
        blue: "#69a7ff",
        magenta: "#c792ea",
        cyan: "#63c5ea",
        white: "#e8ecf6"
      }
    });
    const fit = new FitAddon();
    terminal.loadAddon(fit);
    terminal.open(container);
    terminalRef.current = terminal;
    fitRef.current = fit;
    window.setTimeout(() => fit.fit(), 0);

    terminal.attachCustomKeyEventHandler((event) => {
      if (event.type !== "keydown") return true;
      if (event.ctrlKey && event.shiftKey && event.code === "KeyC") {
        const selection = terminal.getSelection();
        if (selection) void navigator.clipboard.writeText(selection);
        return false;
      }
      if (event.ctrlKey && event.shiftKey && event.code === "KeyV") {
        void navigator.clipboard
          .readText()
          .then((text) => terminal.paste(text))
          .catch(() => undefined);
        return false;
      }
      return true;
    });

    function connect() {
      const existing = socketRef.current;
      if (
        existing &&
        (existing.readyState === WebSocket.OPEN ||
          existing.readyState === WebSocket.CONNECTING)
      ) {
        return;
      }
      setConnection("connecting");
      setMessage("Connecting to the workload PTY…");
      const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
      const socket = new WebSocket(
        `${scheme}//${window.location.host}/w/${encodeURIComponent(
          deploymentId
        )}/ws/terminal`
      );
      socket.binaryType = "arraybuffer";
      socketRef.current = socket;
      socket.onopen = () => {
        setConnection("connected");
        setMessage("Secure shell connected");
        fit.fit();
        sendResize();
        terminal.focus();
      };
      socket.onmessage = (event) => {
        if (typeof event.data === "string") {
          try {
            const control = JSON.parse(event.data);
            if (control.type === "status" && control.state === "disconnected") {
              setConnection("disconnected");
              setMessage("The workload shell disconnected");
            }
          } catch {
            // Ignore malformed control messages.
          }
          return;
        }
        const data = new Uint8Array(event.data as ArrayBuffer);
        if (outputBudget.current + data.byteLength > 4 * 1024 * 1024) {
          setConnection("disconnected");
          setMessage(
            "Terminal rendering fell behind and the stream was paused to protect browser memory. Reconnect to continue."
          );
          socket.close(1013, "client backpressure");
          return;
        }
        outputBudget.current += data.byteLength;
        terminal.write(data, () => {
          outputBudget.current = Math.max(
            0,
            outputBudget.current - data.byteLength
          );
        });
      };
      socket.onerror = () => {
        setConnection("failed");
        setMessage(
          "The terminal could not authenticate. Return to Coresome and open Terminal again."
        );
      };
      socket.onclose = (event) => {
        if (socketRef.current === socket) socketRef.current = null;
        if (event.code !== 1000) {
          setConnection((state) =>
            state === "failed" ? state : "disconnected"
          );
        }
        if (event.code !== 1000 && event.code !== 1013) {
          setMessage(
            "Connection closed. Reconnect creates a new short-lived session to the same instance."
          );
        }
      };
    }
    reconnectRef.current = connect;

    const receive = terminal.onData((value) => {
      const socket = socketRef.current;
      if (socket?.readyState === WebSocket.OPEN) {
        socket.send(new TextEncoder().encode(value));
      }
    });
    const resize = terminal.onResize(sendResize);
    const observer = new ResizeObserver(() => {
      if (container.clientWidth > 0 && container.clientHeight > 0) {
        fit.fit();
        sendResize();
      }
    });
    observer.observe(container);
    connect();

    return () => {
      observer.disconnect();
      receive.dispose();
      resize.dispose();
      const socket = socketRef.current;
      socketRef.current = null;
      socket?.close(1000, "tab closed");
      terminal.dispose();
      terminalRef.current = null;
      fitRef.current = null;
    };
  }, [deploymentId, sendResize]);

  useEffect(() => {
    if (!active) return;
    window.setTimeout(() => {
      fitRef.current?.fit();
      sendResize();
      terminalRef.current?.focus();
    }, 0);
  }, [active, sendResize]);

  async function copySelection() {
    const selection = terminalRef.current?.getSelection() ?? "";
    if (selection) await navigator.clipboard.writeText(selection).catch(()=>setMessage("Copy denied. Use Ctrl+Shift+C."));
  }

  async function paste() {
    try {
      const text = await navigator.clipboard.readText();
      terminalRef.current?.paste(text);
    } catch {
      setMessage("Clipboard permission was denied. Use Ctrl+Shift+V.");
    }
  }

  return (
    <div
      className={`terminal-pane ${active ? "active" : ""}`}
      aria-hidden={!active}
    >
      <div className="terminal-pane-toolbar">
        <span className={`connection-state ${connection}`}>
          <span className="connection-dot" /> {message}
        </span>
        <div>
          <Button
            variant="quiet"
            size="sm"
            onClick={() => void copySelection()}
            aria-label="Copy selected terminal text"
          >
            <Copy size={13} /> Copy
          </Button>
          <Button
            variant="quiet"
            size="sm"
            onClick={() => void paste()}
            aria-label="Paste terminal text"
          >
            <Clipboard size={13} /> Paste
          </Button>
          {(connection === "disconnected" || connection === "failed") && (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => reconnectRef.current()}
            >
              <RotateCw size={13} /> Reconnect
            </Button>
          )}
        </div>
      </div>
      <div
        ref={containerRef}
        className="terminal-surface"
        aria-label="Interactive terminal"
      />
    </div>
  );
}

type SortKey = "name" | "size" | "modified_at";
type PathAction =
  | { kind: "mkdir" }
  | { kind: "rename"; entry: FileEntry }
  | { kind: "move" | "copy" }
  | { kind: "delete" }
  | null;

function joinPath(directory: string, name: string): string {
  const base = directory === "/" ? "" : directory.replace(/\/+$/, "");
  return `${base}/${name}`.replace(/\/+/g, "/");
}

function parentPath(path: string): string {
  if (path === "/") return "/";
  const index = path.lastIndexOf("/");
  return index <= 0 ? "/" : path.slice(0, index);
}

function FileManager({ deploymentId }: { deploymentId: string }) {
  const embedded = window.name.startsWith("coresome-dock-");
  const apiRoot = `/w/${encodeURIComponent(deploymentId)}/files/api`;
  const [csrf, setCsrf] = useState("");
  const [path, setPath] = useState("/");
  const [entries, setEntries] = useState<FileEntry[]>([]);
  const [storage, setStorage] = useState<Storage | null>(null);
  const [truncated, setTruncated] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [sort, setSort] = useState<{ key: SortKey; direction: "asc" | "desc" }>(
    { key: "name", direction: "asc" }
  );
  const [searchText, setSearchText] = useState("");
  const [searchResults, setSearchResults] = useState<FileEntry[] | null>(null);
  const [searchTruncated, setSearchTruncated] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [uploads, setUploads] = useState<UploadTask[]>([]);
  const [downloads, setDownloads] = useState<DownloadTask[]>([]);
  const [action, setAction] = useState<PathAction>(null);
  const [actionValue, setActionValue] = useState("");
  const [actionBusy, setActionBusy] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    let active = true;
    workspaceRequest<{ csrf_token: string }>(`${apiRoot}/session`)
      .then((result) => {
        if (active) setCsrf(result.csrf_token);
      })
      .catch((caught: unknown) => {
        if (active) {
          setError(
            caught instanceof Error
              ? caught.message
              : "File Manager access could not be loaded."
          );
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [apiRoot]);

  useEffect(() => {
    if (!csrf) return;
    let active = true;
    setLoading(true);
    setError("");
    setSelected(new Set());
    workspaceRequest<ListResponse>(
      `${apiRoot}/list?path=${encodeURIComponent(path)}`
    )
      .then((result) => {
        if (!active) return;
        setEntries(result.entries);
        setStorage(result.storage);
        setTruncated(result.truncated);
        setSearchResults(null);
      })
      .catch((caught: unknown) => {
        if (!active) return;
        setError(
          caught instanceof Error
            ? caught.message
            : "The folder could not be loaded."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [apiRoot, csrf, path, revision]);

  const visibleEntries = useMemo(() => {
    const source = searchResults ?? entries;
    return [...source].sort((left, right) => {
      if (left.type === "directory" && right.type !== "directory") return -1;
      if (right.type === "directory" && left.type !== "directory") return 1;
      let comparison = 0;
      if (sort.key === "name") {
        comparison = left.display_name.localeCompare(
          right.display_name,
          undefined,
          { sensitivity: "base", numeric: true }
        );
      } else {
        comparison = Number(left[sort.key]) - Number(right[sort.key]);
      }
      return sort.direction === "asc" ? comparison : -comparison;
    });
  }, [entries, searchResults, sort]);

  const breadcrumbs = useMemo(() => {
    const parts = path.split("/").filter(Boolean);
    const result = [{ label: "workspace", path: "/" }];
    let current = "";
    for (const part of parts) {
      current += `/${part}`;
      result.push({ label: part, path: current });
    }
    return result;
  }, [path]);

  async function mutate(
    endpoint: string,
    body: Record<string, unknown>
  ): Promise<void> {
    if (!csrf) throw new Error("File Manager security token is unavailable.");
    await workspaceRequest<Record<string, unknown>>(`${apiRoot}/${endpoint}`, {
      method: "POST",
      csrf,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
  }

  async function runAction() {
    if (!action) return;
    setActionBusy(true);
    setError("");
    try {
      if (action.kind === "mkdir") {
        const name = actionValue.trim().replaceAll("/", "");
        if (!name) throw new Error("Enter a folder name.");
        await mutate("mkdir", { path: joinPath(path, name) });
      } else if (action.kind === "rename" && action.entry) {
        const name = actionValue.trim().replaceAll("/", "");
        if (!name) throw new Error("Enter a new name.");
        await mutate("rename", {
          source: action.entry.path,
          destination: joinPath(parentPath(action.entry.path), name)
        });
      } else if (action.kind === "move" || action.kind === "copy") {
        const destination = actionValue.trim() || "/";
        for (const selectedPath of selected) {
          const entry = entries.find((item) => item.path === selectedPath);
          if (!entry) continue;
          await mutate(action.kind, {
            source: entry.path,
            destination: joinPath(destination, entry.name)
          });
        }
      } else if (action.kind === "delete") {
        for (const selectedPath of selected) {
          await mutate("delete", { path: selectedPath });
        }
      }
      setAction(null);
      setActionValue("");
      setSelected(new Set());
      setRevision((value) => value + 1);
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The file operation failed."
      );
    } finally {
      setActionBusy(false);
    }
  }

  async function runSearch(event: React.FormEvent) {
    event.preventDefault();
    const query = searchText.trim();
    if (!query) {
      setSearchResults(null);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const result = await workspaceRequest<{
        results: FileEntry[];
        truncated: boolean;
        storage: Storage;
      }>(
        `${apiRoot}/search?path=${encodeURIComponent(
          path
        )}&query=${encodeURIComponent(query)}`
      );
      setSearchResults(result.results);
      setSearchTruncated(result.truncated);
      setStorage(result.storage);
      setSelected(new Set());
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Search could not be completed."
      );
    } finally {
      setLoading(false);
    }
  }

  function toggleSort(key: SortKey) {
    setSort((current) => ({
      key,
      direction:
        current.key === key && current.direction === "asc" ? "desc" : "asc"
    }));
  }

  function openEntry(entry: FileEntry) {
    if (entry.type === "directory" && !entry.unavailable) {
      setPath(entry.path);
    } else if (entry.type === "file") {
      toggleSelected(entry.path);
    }
  }

  function toggleSelected(entryPath: string) {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(entryPath)) next.delete(entryPath);
      else next.add(entryPath);
      return next;
    });
  }

  const updateUpload = useCallback(
    (id: string, patch: Partial<UploadTask>) => {
      setUploads((current) =>
        current.map((task) => (task.id === id ? { ...task, ...patch } : task))
      );
    },
    []
  );

  async function uploadFile(file: File, destinationDirectory: string) {
    const uploadId = randomHex32();
    const controller = new AbortController();
    const task: UploadTask = {
      id: uploadId,
      name: file.name,
      size: file.size,
      since: Date.now(), progress: 0,
      state: "uploading",
      error: "",
      controller
    };
    setUploads((current) => [...current, task]);
    const destination = joinPath(destinationDirectory, file.name.replaceAll("/", "_"));
    try {
      const initialized = await workspaceRequest<{
        offset: number;
        max_chunk_bytes: number;
        completed?: boolean;
      }>(
        `${apiRoot}/uploads/init`,
        {
          method: "POST",
          csrf,
          signal: controller.signal,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            upload_id: uploadId,
            path: destination,
            size: file.size
          })
        }
      );
      let offset = Number(initialized.offset || 0);
      if (initialized.completed) {
        setStorage((current) =>
          (initialized as { storage?: Storage }).storage ?? current
        );
        updateUpload(uploadId, { progress: 100, state: "complete" });
        setRevision((value) => value + 1);
        return;
      }
      const chunkSize = Math.max(
        64 * 1024,
        Math.min(
          Number(initialized.max_chunk_bytes || CHUNK_FALLBACK),
          CHUNK_FALLBACK
        )
      );
      let checksum = "";
      if (file.size <= CHECKSUM_LIMIT) {
        const bytes = await file.arrayBuffer();
        const digest = await crypto.subtle.digest("SHA-256", bytes);
        checksum = Array.from(new Uint8Array(digest), (value) =>
          value.toString(16).padStart(2, "0")
        ).join("");
      }
      let finalized = false;
      while (!finalized) {
        const end = Math.min(file.size, offset + chunkSize);
        const chunk = file.slice(offset, end);
        const final = offset >= file.size || end >= file.size;
        let uploaded = false;
        let lastError: unknown;
        for (let attempt = 0; attempt < 4; attempt += 1) {
          if (controller.signal.aborted) throw new DOMException("Aborted", "AbortError");
          try {
            const result = await workspaceRequest<{
              offset: number;
              storage: Storage;
            }>(
              `${apiRoot}/uploads/${uploadId}?path=${encodeURIComponent(
                destination
              )}&offset=${offset}&size=${file.size}&final=${final}${
                checksum ? `&sha256=${checksum}` : ""
              }`,
              {
                method: "PUT",
                csrf,
                signal: controller.signal,
                headers: { "Content-Type": "application/octet-stream" },
                body: chunk
              }
            );
            offset = Number(result.offset);
            if (result.storage) setStorage(result.storage);
            updateUpload(uploadId, {
              progress: file.size ? Math.min(100, (offset / file.size) * 100) : 100
            });
            if ((result as { finalized?: boolean }).finalized) {
              finalized = true;
            }
            uploaded = true;
            break;
          } catch (caught) {
            if (caught instanceof DOMException && caught.name === "AbortError") {
              throw caught;
            }
            lastError = caught;
            await sleep(350 * 2 ** attempt);
            try {
              const status = await workspaceRequest<{
                offset: number;
                completed?: boolean;
                size?: number;
              }>(
                `${apiRoot}/uploads/${uploadId}`,
                { signal: controller.signal }
              );
              if (status.completed) {
                offset = Number(status.size || file.size);
                finalized = true;
                uploaded = true;
                break;
              }
              offset = Number(status.offset || 0);
              if (offset >= end && !final) {
                uploaded = true;
                break;
              }
            } catch {
              // Retry the same offset when status cannot be fetched.
            }
          }
        }
        if (!uploaded) {
          throw lastError instanceof Error
            ? lastError
            : new Error("The upload did not complete.");
        }
      }
      updateUpload(uploadId, { progress: 100, state: "complete" });
      setRevision((value) => value + 1);
    } catch (caught) {
      if (caught instanceof DOMException && caught.name === "AbortError") {
        updateUpload(uploadId, { state: "cancelled", error: "Cancelled" });
      } else {
        updateUpload(uploadId, {
          state: "error",
          error:
            caught instanceof Error
              ? caught.message
              : "Upload failed."
        });
      }
    }
  }

  async function uploadFiles(files: File[]) {
    const target = path;
    let next = 0;
    async function worker() {
      while (next < files.length) {
        const current = files[next];
        next += 1;
        await uploadFile(current, target);
      }
    }
    await Promise.all([worker(), worker()]);
  }

  async function cancelUpload(task: UploadTask) {
    task.controller.abort();
    updateUpload(task.id, { state: "cancelled", error: "Cancelling…" });
    try {
      await workspaceRequest(`${apiRoot}/uploads/${task.id}`, {
        method: "DELETE",
        csrf
      });
      updateUpload(task.id, { error: "Cancelled; partial data removed." });
      setRevision((value) => value + 1);
    } catch {
      updateUpload(task.id, {
        error: "Cancelled locally; partial data will be removed on cleanup."
      });
    }
  }

  function updateDownload(id: string, patch: Partial<DownloadTask>) {
    setDownloads((current) =>
      current.map((task) => (task.id === id ? { ...task, ...patch } : task))
    );
  }

  async function downloadFile(entry: FileEntry) {
    const id = randomHex32();
    setDownloads((current) => [
      ...current,
      {
        id,
        name: entry.name,
        size: entry.size,
        since: Date.now(), progress: 0,
        state: "downloading",
        error: ""
      }
    ]);
    const picker = (window as unknown as {
      showSaveFilePicker?: (options: object) => Promise<{
        createWritable: () => Promise<{
          write: (value: {
            type: "write";
            position: number;
            data: Uint8Array;
          }) => Promise<void>;
          close: () => Promise<void>;
          abort: () => Promise<void>;
        }>;
      }>;
    }).showSaveFilePicker;
    if (!picker) {
      const anchor = document.createElement("a");
      anchor.href = `${apiRoot}/download?path=${encodeURIComponent(entry.path)}`;
      anchor.download = entry.name;
      anchor.rel = "noopener";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      updateDownload(id, {
        state: "handed-off",
        error: "Follow progress in your browser’s downloads."
      });
      return;
    }
    let writable: {
      write: (value: {
        type: "write";
        position: number;
        data: Uint8Array;
      }) => Promise<void>;
      close: () => Promise<void>;
      abort: () => Promise<void>;
    } | null = null;
    try {
      const handle = await picker({ suggestedName: entry.name });
      writable = await handle.createWritable();
      let offset = 0;
      let failures = 0;
      while (offset < entry.size) {
        const end = Math.min(entry.size - 1, offset + DOWNLOAD_CHUNK - 1);
        try {
          const response = await fetch(
            `${apiRoot}/download?path=${encodeURIComponent(entry.path)}`,
            {
              credentials: "same-origin",
              headers: { Range: `bytes=${offset}-${end}` }
            }
          );
          if (!response.ok || !response.body) {
            throw new Error(`Download returned HTTP ${response.status}`);
          }
          const reader = response.body.getReader();
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            await writable.write({
              type: "write",
              position: offset,
              data: value
            });
            offset += value.byteLength;
            failures = 0;
            updateDownload(id, {
              progress: (offset / entry.size) * 100
            });
            if (offset > end + 1) {
              throw new Error("The download exceeded the requested range.");
            }
          }
        } catch (caught) {
          failures += 1;
          if (failures >= 4) throw caught;
          await sleep(400 * 2 ** failures);
        }
      }
      await writable.close();
      updateDownload(id, { progress: 100, state: "complete" });
    } catch (caught) {
      if (writable) await writable.abort().catch(() => undefined);
      if (caught instanceof DOMException && caught.name === "AbortError") {
        updateDownload(id, { state: "cancelled", error: "Download cancelled" });
        return;
      }
      updateDownload(id, {
        state: "error",
        error:
          caught instanceof Error ? caught.message : "Download failed."
      });
    }
  }

  async function downloadSelectedZip() {
    const files = selectedEntries.filter(
      (entry) => entry.type === "file" && !entry.unavailable
    );
    if (!files.length) {
      setError("Select at least one regular file to download as ZIP.");
      return;
    }
    try {
      const result = await workspaceRequest<{
        url: string;
        count: number;
        total_bytes: number;
      }>(`${apiRoot}/archive`, {
        method: "POST",
        csrf,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ paths: files.map((entry) => entry.path) })
      });
      const anchor = document.createElement("a");
      anchor.href = result.url;
      anchor.download = "coresome-files.zip";
      anchor.rel = "noopener";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setDownloads((current) => [
        ...current,
        {
          id: randomHex32(),
          name: `coresome-files.zip (${result.count} files)`,
          size: result.total_bytes,
          since: Date.now(), progress: 0,
          state: "handed-off",
          error: "Streamed ZIP started in the browser download manager."
        }
      ]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ZIP download failed.");
    }
  }

  function openAction(next: PathAction) {
    setAction(next);
    if (next?.kind === "rename" && next.entry) {
      setActionValue(next.entry.name);
    } else if (next?.kind === "move" || next?.kind === "copy") {
      setActionValue(path);
    } else if (next?.kind === "mkdir") {
      setActionValue("");
    } else {
      setActionValue("");
    }
  }

  const selectedEntries = entries.filter((entry) =>
    selected.has(entry.path)
  );
  const actionTitle =
    action?.kind === "mkdir"
      ? "Create folder"
      : action?.kind === "rename"
        ? "Rename item"
        : action?.kind === "move"
          ? "Move selected items"
          : action?.kind === "copy"
            ? "Copy selected items"
            : "Delete selected items";

  return (
    <main
      className={`workspace-page file-workspace ${dragging ? "dragging" : ""} ${embedded ? "workspace-embedded" : ""}`}
      onDragEnter={(event) => {
        if (event.dataTransfer.types.includes("Files")) {
          event.preventDefault();
          setDragging(true);
        }
      }}
      onDragOver={(event) => {
        if (event.dataTransfer.types.includes("Files")) event.preventDefault();
      }}
      onDragLeave={(event) => {
        if (event.currentTarget === event.target) setDragging(false);
      }}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        const files = Array.from(event.dataTransfer.files);
        if (files.length) void uploadFiles(files);
      }}
    >
      <header className="workspace-header">
        <div>
          <span className="brand-symbol" role="img" aria-label="Coresome — File Manager" />
          <h1>File Manager</h1>
          <p>Drop files here to upload. Encrypted files survive restarts and are deleted on termination.</p>
        </div>
        <div className="workspace-header-actions">
          {!embedded && <ThemeToggle />}
          <input
            ref={fileInput}
            type="file"
            multiple
            hidden
            onChange={(event) => {
              const files = Array.from(event.target.files ?? []);
              event.target.value = "";
              if (files.length) void uploadFiles(files);
            }}
          />
          <Button size="sm" onClick={() => fileInput.current?.click()}>
            <Upload size={15} /> Upload files
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => openAction({ kind: "mkdir" })}
          >
            <FolderPlus size={15} /> New folder
          </Button>
        </div>
      </header>

      {dragging && (
        <div className="drop-overlay">
          <Upload size={36} />
          <strong>Drop files to upload to {path}</strong>
          <span>Data streams directly to this instance.</span>
        </div>
      )}

      {error && (
        <Notice tone="danger" title="File Manager">
          {error}
        </Notice>
      )}

      <section className="file-toolbar">
        <nav className="breadcrumbs" aria-label="Folder breadcrumbs">
          {breadcrumbs.map((item, index) => (
            <React.Fragment key={item.path}>
              {index > 0 && <span>/</span>}
              <button
                type="button"
                onClick={() => {
                  setSearchResults(null);
                  setPath(item.path);
                }}
              >
                {item.label}
              </button>
            </React.Fragment>
          ))}
        </nav>
        <form className="file-search" onSubmit={runSearch}>
          <Search size={14} />
          <input
            value={searchText}
            onChange={(event) => setSearchText(event.target.value)}
            placeholder="Search this folder"
            aria-label="Search this folder"
          />
          {searchResults !== null && (
            <button
              type="button"
              aria-label="Clear search"
              onClick={() => {
                setSearchText("");
                setSearchResults(null);
              }}
            >
              <X size={13} />
            </button>
          )}
          <button type="submit">Search</button>
        </form>
      </section>

      <section className="file-selection-bar">
        <div>
          <Button
            variant="quiet"
            size="sm"
            disabled={path === "/"}
            onClick={() => setPath(parentPath(path))}
          >
            <ArrowUp size={14} /> Up
          </Button>
          <Button
            variant="quiet"
            size="sm"
            onClick={() => setRevision((value) => value + 1)}
          >
            <RefreshCw size={14} /> Refresh
          </Button>
        </div>
        {selected.size > 0 && <div>
          <span>{selected.size} selected</span>
          <Button
            variant="secondary"
            size="sm"
            disabled={selectedEntries.length !== 1}
            onClick={() =>
              openAction({
                kind: "rename",
                entry: selectedEntries[0]
              })
            }
          >
            <FilePlus2 size={14} /> Rename
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={!selected.size}
            onClick={() => openAction({ kind: "move" })}
          >
            <FolderInput size={14} /> Move
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={!selected.size}
            onClick={() => openAction({ kind: "copy" })}
          >
            <Copy size={14} /> Copy
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={!selectedEntries.some((entry) => entry.type === "file" && !entry.unavailable)}
            onClick={() => void downloadSelectedZip()}
          >
            <Download size={14} /> Download ZIP
          </Button>
          <Button
            variant="danger"
            size="sm"
            disabled={!selected.size}
            onClick={() => openAction({ kind: "delete" })}
          >
            <Trash2 size={14} /> Delete
          </Button>
        </div>}
      </section>

      {storage && (
        <section className="storage-meter" aria-label="Workspace storage">
          <div>
            <strong>
              {formatBytes(storage.used_bytes)} used of{" "}
              {formatBytes(storage.total_bytes)}
            </strong>
            <span>{formatBytes(storage.free_bytes)} remaining</span>
          </div>
          <progress
            aria-label="Storage used" max={Math.max(1, storage.total_bytes)}
            value={storage.used_bytes}
          />
        </section>
      )}

      <section className="file-table-shell">
        {searchResults !== null && (
          <div className="search-result-note">
            <Search size={14} /> {searchResults.length} result
            {searchResults.length === 1 ? "" : "s"} for “{searchText}”
            {searchTruncated ? " · result limit reached" : ""}
          </div>
        )}
        {truncated && (
          <div className="search-result-note">
            This folder contains more than 5,000 items; only the first 5,000
            are shown.
          </div>
        )}
        <table className="file-table">
          <thead>
            <tr>
              <th className="file-check">
                <input
                  type="checkbox"
                  aria-label="Select all visible items"
                  checked={
                    visibleEntries.length > 0 &&
                    visibleEntries.every((entry) => selected.has(entry.path))
                  }
                  onChange={(event) => {
                    if (event.target.checked) {
                      setSelected(
                        new Set(visibleEntries.map((entry) => entry.path))
                      );
                    } else {
                      setSelected(new Set());
                    }
                  }}
                />
              </th>
              <th>
                <button type="button" onClick={() => toggleSort("name")}>
                  Name{" "}
                  {sort.key === "name" ? (
                    sort.direction === "asc" ? (
                      <ArrowUp size={12} />
                    ) : (
                      <ArrowDown size={12} />
                    )
                  ) : (
                    <ArrowUpDown size={12} />
                  )}
                </button>
              </th>
              <th>
                <button type="button" onClick={() => toggleSort("size")}>
                  Size{" "}
                  {sort.key === "size" ? (
                    sort.direction === "asc" ? (
                      <ArrowUp size={12} />
                    ) : (
                      <ArrowDown size={12} />
                    )
                  ) : (
                    <ArrowUpDown size={12} />
                  )}
                </button>
              </th>
              <th>
                <button type="button" onClick={() => toggleSort("modified_at")}>
                  Modified{" "}
                  {sort.key === "modified_at" ? (
                    sort.direction === "asc" ? (
                      <ArrowUp size={12} />
                    ) : (
                      <ArrowDown size={12} />
                    )
                  ) : (
                    <ArrowUpDown size={12} />
                  )}
                </button>
              </th>
              <th aria-label="Actions" />
            </tr>
          </thead>
          <tbody>
            {visibleEntries.map((entry) => (
              <tr
                key={entry.path}
                className={`${selected.has(entry.path) ? "selected" : ""} ${
                  entry.unavailable ? "unavailable" : ""
                }`}
              >
                <td className="file-check">
                  <input
                    type="checkbox"
                    checked={selected.has(entry.path)}
                    disabled={entry.unavailable}
                    aria-label={`Select ${entry.display_name}`}
                    onChange={() => toggleSelected(entry.path)}
                  />
                </td>
                <td>
                  <button
                    type="button"
                    className="file-name"
                    disabled={entry.unavailable}
                    onClick={() => openEntry(entry)}
                  >
                    {entry.type === "file" && !entry.unavailable && /\.(png|jpe?g|webp|gif|webm|mp4)$/i.test(entry.name) ? (
                      /\.(webm|mp4)$/i.test(entry.name) ? (
                        <video
                          className="file-thumb"
                          src={`${apiRoot}/preview?path=${encodeURIComponent(entry.path)}`}
                          muted
                          preload="metadata"
                          aria-label={`Preview ${entry.display_name}`}
                        />
                      ) : (
                        <img
                          className="file-thumb"
                          src={`${apiRoot}/preview?path=${encodeURIComponent(entry.path)}`}
                          loading="lazy"
                          alt=""
                        />
                      )
                    ) : entry.type === "directory" ? (
                      <Folder size={17} />
                    ) : (
                      <File size={17} />
                    )}
                    <span title={entry.display_name}>{entry.display_name}</span>
                    {entry.type === "symlink" && <small>symlink · not followed</small>}
                    {entry.unavailable && <small>unsupported filename</small>}
                  </button>
                  <small className="file-date">{new Date(entry.modified_at * 1000).toLocaleString()}</small>
                </td>
                <td>
                  {entry.type === "directory" ? "—" : formatBytes(entry.size)}
                </td>
                <td>{new Date(entry.modified_at * 1000).toLocaleString()}</td>
                <td className="file-actions">
                  {entry.type === "file" && !entry.unavailable && (
                    <Button
                      variant="quiet"
                      size="sm"
                      onClick={() => void downloadFile(entry)}
                      aria-label={`Download ${entry.display_name}`}
                    >
                      <Download size={14} />
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!loading && visibleEntries.length === 0 && (
          <div className="file-empty">
            <FolderTree size={28} />
            <strong>{searchResults === null ? "This folder is empty" : "No matches"}</strong>
            <span>
              {searchResults === null
                ? "Files stay here through stops and restarts. Terminating the instance deletes them."
                : "Try a different search term or folder."}
            </span>
            {searchResults === null && <Button variant="secondary" onClick={() => fileInput.current?.click()}><Upload size={15} /> Choose files</Button>}
          </div>
        )}
        {loading && <div className="file-loading" role="status">Loading folder…</div>}
      </section>

      {(uploads.length > 0 || downloads.length > 0) && (
        <section className="transfer-panel" aria-label="File transfers">
          <div className="transfer-heading">
            <strong>Transfers</strong>
            <button
              type="button"
              onClick={() => {
                setUploads((current) =>
                  current.filter(
                    (task) => task.state === "uploading" || task.state === "queued"
                  )
                );
                setDownloads(current=>current.filter(task=>task.state==="downloading"));
              }}
            >
              Clear finished
            </button>
          </div>
          {uploads.map((task) => (
            <div className="transfer-row" key={`upload-${task.id}`}>
              <Upload size={14} />
              <div>
                <strong>{task.name}</strong>
                <span role="status">
                  {task.state === "complete"
                    ? "Upload complete"
                    : task.state === "error"
                      ? task.error
                      : task.state === "cancelled"
                        ? task.error || "Cancelled"
                        : formatBytes(task.size)}
                </span>
                {task.state === "uploading" && <WorkProgress label="Uploading" since={task.since} done={Math.floor(task.progress)} total={100} unit="percent"/>}
              </div>
              {(task.state === "uploading" || task.state === "queued") && (
                <button
                  type="button"
                  aria-label={`Cancel upload ${task.name}`}
                  onClick={() => void cancelUpload(task)}
                >
                  <Square size={13} /> Cancel
                </button>
              )}
            </div>
          ))}
          {downloads.map((task) => (
            <div className="transfer-row" key={`download-${task.id}`}>
              <Download size={14} />
              <div>
                <strong>{task.name}</strong>
                <span role="status">
                  {task.state === "handed-off" || task.state === "cancelled" ? task.error || "Cancelled" : task.state === "complete"
                    ? task.error || "Download complete"
                    : task.state === "error"
                      ? task.error
                      : formatBytes(task.size)}
                </span>
                {task.state === "downloading" && <WorkProgress label="Downloading" since={task.since} done={Math.floor(task.progress)} total={100} unit="percent"/>}
              </div>
            </div>
          ))}
        </section>
      )}

      <Modal
        open={action !== null}
        title={actionTitle}
        description={
          action?.kind === "delete"
            ? "This cannot be undone."
            : action?.kind === "move" || action?.kind === "copy"
              ? "Enter an existing folder inside /workspace."
              : undefined
        }
        onClose={() => !actionBusy && setAction(null)}
        footer={
          <>
            <Button
              variant="secondary"
              disabled={actionBusy}
              onClick={() => setAction(null)}
            >
              Cancel
            </Button>
            <Button
              variant={action?.kind === "delete" ? "danger" : "primary"}
              disabled={actionBusy}
              onClick={() => void runAction()}
            >
              {actionBusy ? "Working…" : "Confirm"}
            </Button>
          </>
        }
      >
        {action?.kind === "delete" ? (
          <Notice tone="danger" title={`Delete ${selectedEntries.length} selected item${selectedEntries.length === 1 ? "" : "s"}?`}>
            Folders are deleted recursively. Symbolic links are removed without
            following them.
          </Notice>
        ) : (
          <label className="field">
            <span>
              {action?.kind === "rename"
                ? "New name"
                : action?.kind === "mkdir"
                  ? "Folder name"
                  : "Destination folder"}
            </span>
            <input
              value={actionValue}
              onChange={(event) => setActionValue(event.target.value)}
              autoFocus
              onKeyDown={(event) => {
                if (event.key === "Enter") void runAction();
              }}
            />
          </label>
        )}
      </Modal>
    </main>
  );
}
