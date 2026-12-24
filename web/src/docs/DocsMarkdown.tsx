import React, { useMemo, useState } from "react";
import { AlertTriangle, Check, Copy, Info, Lightbulb } from "lucide-react";
import { Link } from "../router";

type MarkdownBlock =
  | { type: "heading"; level: number; id: string; text: string }
  | { type: "paragraph"; text: string }
  | { type: "list"; ordered: boolean; items: string[] }
  | { type: "code"; language: string; code: string }
  | { type: "table"; head: string[]; rows: string[][] }
  | { type: "quote"; text: string }
  | { type: "image"; src: string; alt: string }
  | { type: "callout"; tone: "note" | "tip" | "warning"; title?: string; blocks: MarkdownBlock[] }
  | { type: "tabs"; tabs: Array<{ label: string; blocks: MarkdownBlock[] }> }
  | { type: "dynamic"; name: string }
  | { type: "hr" };

const DYNAMIC_DIRECTIVES = new Set([
  "pricing-table",
  "pricing-calculator",
  "model-catalog",
  "architecture-diagram",
  "platform-status",
]);

const KEYWORDS: Record<string, Set<string>> = {
  python: new Set([
    "and", "as", "assert", "async", "await", "break", "class", "continue",
    "def", "del", "elif", "else", "except", "False", "finally", "for",
    "from", "global", "if", "import", "in", "is", "lambda", "None", "nonlocal",
    "not", "or", "pass", "raise", "return", "True", "try", "while", "with", "yield",
  ]),
  javascript: new Set([
    "await", "async", "break", "case", "catch", "class", "const", "continue",
    "default", "else", "export", "false", "finally", "for", "from", "function",
    "if", "import", "in", "let", "new", "null", "of", "return", "throw", "true",
    "try", "typeof", "undefined", "var", "while",
  ]),
  typescript: new Set([
    "as", "async", "await", "boolean", "break", "case", "catch", "class", "const",
    "continue", "default", "else", "export", "false", "finally", "for", "from",
    "function", "if", "import", "interface", "let", "new", "null", "number", "of",
    "return", "string", "throw", "true", "try", "type", "undefined", "unknown", "while",
  ]),
  bash: new Set([
    "case", "do", "done", "elif", "else", "esac", "export", "fi", "for", "if",
    "in", "local", "readonly", "return", "set", "then", "until", "while",
  ]),
  json: new Set(["true", "false", "null"]),
};

const LANGUAGE_ALIASES: Record<string, string> = {
  js: "javascript",
  jsx: "javascript",
  ts: "typescript",
  tsx: "typescript",
  py: "python",
  sh: "bash",
  shell: "bash",
  powershell: "bash",
  sshconfig: "text",
};

function normalizeLanguage(language: string): string {
  const value = language.trim().toLowerCase();
  return LANGUAGE_ALIASES[value] ?? value;
}

function slugify(value: string): string {
  return value
    .normalize("NFKD")
    .replace(/[^a-zA-Z0-9\s-]/g, "")
    .trim()
    .toLowerCase()
    .replace(/[-\s]+/g, "-");
}

function splitTableRow(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((cell) => cell.trim());
}

function isTableSeparator(line: string): boolean {
  return /^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line);
}

function isSpecialStart(lines: string[], index: number): boolean {
  const line = lines[index] ?? "";
  return (
    /^#{1,6}\s/.test(line) ||
    /^```|^~~~/.test(line) ||
    /^:::(?:note|tip|warning|tabs|pricing-table|pricing-calculator|model-catalog|architecture-diagram|platform-status)\b/.test(line) ||
    /^>\s?/.test(line) ||
    /^!\[[^\]]*\]\([^)]+\)$/.test(line.trim()) ||
    /^[-*]\s+/.test(line) ||
    /^\d+\.\s+/.test(line) ||
    (line.includes("|") && isTableSeparator(lines[index + 1] ?? "")) ||
    /^---+$/.test(line.trim())
  );
}

function parseTabs(lines: string[]): { blocks: MarkdownBlock[]; next: number } {
  const tabs: Array<{ label: string; blocks: MarkdownBlock[] }> = [];
  let index = 1;
  while (index < lines.length && lines[index].trim() !== ":::endtabs") {
    const marker = lines[index].trim();
    if (!marker.startsWith("::tab ")) {
      index += 1;
      continue;
    }
    const label = marker.replace(/^::tab\s+/, "");
    const body: string[] = [];
    index += 1;
    while (index < lines.length && lines[index].trim() !== "::endtab") {
      body.push(lines[index]);
      index += 1;
    }
    tabs.push({ label, blocks: parseBlocks(body) });
    index += 1;
  }
  return { blocks: [{ type: "tabs", tabs }], next: index + 1 };
}

function parseBlocks(lines: string[]): MarkdownBlock[] {
  const blocks: MarkdownBlock[] = [];
  const headingIds = new Map<string, number>();
  let index = 0;

  while (index < lines.length) {
    const raw = lines[index];
    const line = raw.trimEnd();
    if (!line.trim()) {
      index += 1;
      continue;
    }

    const fence = line.match(/^\s*(```|~~~)\s*([^\s]*)/);
    if (fence) {
      const marker = fence[1];
      const language = normalizeLanguage(fence[2] || "text");
      const code: string[] = [];
      index += 1;
      while (index < lines.length && !lines[index].trimStart().startsWith(marker)) {
        code.push(lines[index]);
        index += 1;
      }
      index += 1;
      blocks.push({ type: "code", language, code: code.join("\n") });
      continue;
    }

    const heading = line.match(/^(#{1,6})\s+(.+?)\s*#*$/);
    if (heading) {
      const level = heading[1].length;
      const text = heading[2].replace(/[`*_]/g, "").trim();
      const base = slugify(text);
      const used = headingIds.get(base) ?? 0;
      headingIds.set(base, used + 1);
      const id = used === 0 ? base : `${base}-${used + 1}`;
      blocks.push({ type: "heading", level, id, text });
      index += 1;
      continue;
    }

    const directive = line.trim().match(/^:::(note|tip|warning)\s*(.*)$/);
    if (directive) {
      const tone = directive[1] as "note" | "tip" | "warning";
      const title = directive[2].trim() || undefined;
      const body: string[] = [];
      index += 1;
      while (index < lines.length && lines[index].trim() !== ":::end") {
        body.push(lines[index]);
        index += 1;
      }
      index += 1;
      blocks.push({ type: "callout", tone, title, blocks: parseBlocks(body) });
      continue;
    }

    if (line.trim() === ":::tabs") {
      const parsed = parseTabs(lines.slice(index));
      blocks.push(...parsed.blocks);
      index += parsed.next;
      continue;
    }

    const dynamic = line.trim().match(/^:::([a-z-]+)$/);
    if (dynamic && DYNAMIC_DIRECTIVES.has(dynamic[1])) {
      blocks.push({ type: "dynamic", name: dynamic[1] });
      index += 1;
      continue;
    }

    const image = line.trim().match(/^!\[([^\]]*)\]\(([^)\s]+)\)$/);
    if (image) {
      blocks.push({ type: "image", alt: image[1], src: image[2] });
      index += 1;
      continue;
    }

    if (/^---{3,}$/.test(line.trim())) {
      blocks.push({ type: "hr" });
      index += 1;
      continue;
    }

    if (/^>\s?/.test(line)) {
      const quote: string[] = [];
      while (index < lines.length && /^>\s?/.test(lines[index])) {
        quote.push(lines[index].replace(/^>\s?/, ""));
        index += 1;
      }
      blocks.push({ type: "quote", text: quote.join(" ") });
      continue;
    }

    if (line.includes("|") && isTableSeparator(lines[index + 1] ?? "")) {
      const head = splitTableRow(line);
      const rows: string[][] = [];
      index += 2;
      while (index < lines.length && lines[index].includes("|") && lines[index].trim()) {
        rows.push(splitTableRow(lines[index]));
        index += 1;
      }
      blocks.push({ type: "table", head, rows });
      continue;
    }

    const unordered = line.match(/^\s*[-*]\s+(.+)$/);
    const ordered = line.match(/^\s*\d+\.\s+(.+)$/);
    if (unordered || ordered) {
      const isOrdered = Boolean(ordered);
      const items: string[] = [];
      while (index < lines.length) {
        const item = isOrdered
          ? lines[index].match(/^\s*\d+\.\s+(.+)$/)
          : lines[index].match(/^\s*[-*]\s+(.+)$/);
        if (!item) break;
        items.push(item[1]);
        index += 1;
      }
      blocks.push({ type: "list", ordered: isOrdered, items });
      continue;
    }

    const paragraph: string[] = [line.trim()];
    index += 1;
    while (index < lines.length && lines[index].trim() && !isSpecialStart(lines, index)) {
      paragraph.push(lines[index].trim());
      index += 1;
    }
    blocks.push({ type: "paragraph", text: paragraph.join(" ") });
  }

  return blocks;
}

function renderInline(text: string, keyPrefix: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  const pattern = /`([^`]+)`|\*\*([^*]+)\*\*|\*([^*]+)\*|\[([^\]]+)\]\(([^)\s]+)(?:\s+"[^"]*")?\)/g;
  let cursor = 0;
  let match: RegExpExecArray | null;
  let index = 0;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > cursor) {
      nodes.push(text.slice(cursor, match.index));
    }
    const key = `${keyPrefix}-${index++}`;
    if (match[1] !== undefined) {
      nodes.push(<code key={key} className="docs-inline-code">{match[1]}</code>);
    } else if (match[2] !== undefined) {
      nodes.push(<strong key={key}>{match[2]}</strong>);
    } else if (match[3] !== undefined) {
      nodes.push(<em key={key}>{match[3]}</em>);
    } else if (match[4] !== undefined && match[5] !== undefined) {
      const href = match[5];
      const label = match[4];
      if (href.startsWith("#")) {
        nodes.push(<a key={key} href={href}>{label}</a>);
      } else if (href.startsWith("/") && !href.startsWith("//")) {
        nodes.push(<Link key={key} to={href}>{label}</Link>);
      } else {
        const external = /^https?:\/\//.test(href);
        nodes.push(
          <a key={key} href={href} {...(external ? { target: "_blank", rel: "noreferrer" } : {})}>
            {label}
          </a>
        );
      }
    }
    cursor = pattern.lastIndex;
  }
  if (cursor < text.length) nodes.push(text.slice(cursor));
  return nodes;
}

function tokenizeCode(code: string, language: string): React.ReactNode[] {
  const keywords = KEYWORDS[language] ?? new Set<string>();
  const commentPattern = ["python", "bash"].includes(language)
    ? "#.*"
    : ["javascript", "typescript"].includes(language)
      ? "//.*"
      : null;
  const pattern = new RegExp(
    [
      "(?:\"\"\"[\\s\\S]*?\"\"\"|'''[\\s\\S]*?''')",
      "\"(?:\\\\.|[^\"\\\\])*\"",
      "'(?:\\\\.|[^'\\\\])*'",
      "`(?:\\\\.|[^`\\\\])*`",
      commentPattern,
      "\\b\\d+(?:\\.\\d+)?\\b",
      "\\b[A-Za-z_][A-Za-z0-9_-]*\\b",
    ]
      .filter(Boolean)
      .join("|"),
    "g"
  );
  const nodes: React.ReactNode[] = [];
  let cursor = 0;
  let index = 0;
  let match: RegExpExecArray | null;
  while ((match = pattern.exec(code)) !== null) {
    if (match.index > cursor) nodes.push(code.slice(cursor, match.index));
    const token = match[0];
    let className = "";
    if (/^\s*$/.test(token)) className = "";
    else if (commentPattern && (token.startsWith("#") || token.startsWith("//"))) className = "docs-token-comment";
    else if (/^["'`]/.test(token)) className = "docs-token-string";
    else if (/^\d/.test(token)) className = "docs-token-number";
    else if (keywords.has(token)) className = "docs-token-keyword";
    nodes.push(
      <span key={`token-${index++}`} className={className || undefined}>
        {token}
      </span>
    );
    cursor = pattern.lastIndex;
  }
  if (cursor < code.length) nodes.push(code.slice(cursor));
  return nodes;
}

async function writeClipboard(text: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.select();
  document.execCommand("copy");
  textarea.remove();
}

export function CodeBlock({ code, language }: { code: string; language: string }) {
  const [copied, setCopied] = useState(false);
  const label = language === "text" ? "Plain text" : language;
  const lines = useMemo(() => tokenizeCode(code, language), [code, language]);

  async function copy() {
    try {
      await writeClipboard(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="docs-code-block">
      <div className="docs-code-head">
        <span>{label}</span>
        <button type="button" onClick={copy} aria-label={`Copy ${label} code`}>
          {copied ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre><code>{lines}</code></pre>
    </div>
  );
}

function TabsBlock({ tabs }: { tabs: Array<{ label: string; blocks: MarkdownBlock[] }> }) {
  const [active, setActive] = useState(0);
  const selected = tabs[Math.min(active, Math.max(tabs.length - 1, 0))];
  if (!selected) return null;
  return (
    <div className="docs-tabs">
      <div className="docs-tab-list" role="tablist" aria-label="Code language">
        {tabs.map((tab, index) => (
          <button
            key={tab.label}
            type="button"
            id={`docs-tab-${index}`}
            role="tab"
            aria-selected={index === active}
            aria-controls={`docs-tab-panel-${index}`}
            onClick={() => setActive(index)}
          >
            {tab.label}
          </button>
        ))}
      </div>
      <div
        id={`docs-tab-panel-${active}`}
        role="tabpanel"
        aria-labelledby={`docs-tab-${active}`}
      >
        <BlockList blocks={selected.blocks} renderDynamic={() => null} tabContent />
      </div>
    </div>
  );
}

function Callout({ tone, title, children }: { tone: "note" | "tip" | "warning"; title?: string; children: React.ReactNode }) {
  const Icon = tone === "warning" ? AlertTriangle : tone === "tip" ? Lightbulb : Info;
  const fallback = tone === "warning" ? "Warning" : tone === "tip" ? "Tip" : "Note";
  return (
    <aside className={`docs-callout docs-callout-${tone}`} aria-label={title || fallback}>
      <Icon size={18} aria-hidden="true" />
      <div>
        <strong>{title || fallback}</strong>
        {children}
      </div>
    </aside>
  );
}

function BlockList({
  blocks,
  renderDynamic,
  tabContent = false,
}: {
  blocks: MarkdownBlock[];
  renderDynamic: (name: string) => React.ReactNode;
  tabContent?: boolean;
}) {
  return (
    <>
      {blocks.map((block, blockIndex) => {
        const key = `${block.type}-${blockIndex}`;
        if (block.type === "heading") {
          if (block.level === 1) return null;
          const Tag = block.level === 2 ? "h2" : block.level === 3 ? "h3" : "h4";
          return (
            <Tag key={key} id={block.id} className="docs-heading">
              {block.text}
              <a className="docs-heading-anchor" href={`#${block.id}`} aria-label={`Link to ${block.text}`}>#</a>
            </Tag>
          );
        }
        if (block.type === "paragraph") {
          return <p key={key}>{renderInline(block.text, key)}</p>;
        }
        if (block.type === "list") {
          const Tag = block.ordered ? "ol" : "ul";
          return (
            <Tag key={key}>
              {block.items.map((item, itemIndex) => (
                <li key={`${key}-${itemIndex}`}>{renderInline(item, `${key}-${itemIndex}`)}</li>
              ))}
            </Tag>
          );
        }
        if (block.type === "code") {
          return <CodeBlock key={key} code={block.code} language={block.language} />;
        }
        if (block.type === "table") {
          return (
            <div key={key} className="docs-table-wrap" tabIndex={0} role="region" aria-label="Documentation table">
              <table className="docs-table">
                <thead>
                  <tr>
                    {block.head.map((cell, cellIndex) => (
                      <th key={`${key}-head-${cellIndex}`} scope="col">{renderInline(cell, `${key}-head-${cellIndex}`)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {block.rows.map((row, rowIndex) => (
                    <tr key={`${key}-row-${rowIndex}`}>
                      {row.map((cell, cellIndex) => (
                        <td key={`${key}-row-${rowIndex}-${cellIndex}`}>{renderInline(cell, `${key}-row-${rowIndex}-${cellIndex}`)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        if (block.type === "quote") {
          return <blockquote key={key}>{renderInline(block.text, key)}</blockquote>;
        }
        if (block.type === "image") {
          return (
            <figure key={key} className="docs-figure">
              <img src={block.src} alt={block.alt} loading="lazy" decoding="async" />
              {block.alt && <figcaption>{block.alt}</figcaption>}
            </figure>
          );
        }
        if (block.type === "callout") {
          return (
            <Callout key={key} tone={block.tone} title={block.title}>
              <BlockList blocks={block.blocks} renderDynamic={renderDynamic} />
            </Callout>
          );
        }
        if (block.type === "tabs") {
          return tabContent ? null : <TabsBlock key={key} tabs={block.tabs} />;
        }
        if (block.type === "dynamic") {
          return <React.Fragment key={key}>{renderDynamic(block.name)}</React.Fragment>;
        }
        if (block.type === "hr") return <hr key={key} />;
        return null;
      })}
    </>
  );
}

export function DocsMarkdown({
  source,
  renderDynamic,
}: {
  source: string;
  renderDynamic: (name: string) => React.ReactNode;
}) {
  const blocks = useMemo(() => parseBlocks(source.split(/\r?\n/)), [source]);
  return (
    <div className="docs-markdown">
      <BlockList blocks={blocks} renderDynamic={renderDynamic} />
    </div>
  );
}
