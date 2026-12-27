import React, { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Command,
  FileText,
  Home,
  Menu,
  Search,
  X,
} from "lucide-react";
import { Logo, ThemeToggle } from "../components";
import { Link, useRouter } from "../router";
import { DocsDynamic } from "./DocsDynamic";
import { DocsMarkdown } from "./DocsMarkdown";
import generated from "./generated.json";
import searchIndex from "./search-index.json";

type Heading = { level: number; id: string; text: string };
type Article = {
  slug: string;
  title: string;
  description: string;
  category_id: string;
  category_title: string;
  read_minutes: number;
  keywords: string[];
  content: string;
  headings: Heading[];
  previous: string | null;
  next: string | null;
};
type Category = {
  id: string;
  title: string;
  description: string;
  articles: Array<{ slug: string; title: string }>;
};
type SearchRecord = {
  slug: string;
  title: string;
  description: string;
  category: string;
  keywords: string[];
  headings: string[];
  text: string;
};

const articles = generated.articles as Article[];
const categories = generated.categories as Category[];
const articleBySlug = new Map(articles.map((article) => [article.slug, article]));
const searchRecords = searchIndex as SearchRecord[];

const POPULAR_SLUGS = [
  "quickstart",
  "first-instance",
  "public-ssh",
  "vllm",
  "billing-payments",
  "security-model",
];

function normalizeSearch(value: string): string {
  return value.toLowerCase().normalize("NFKD").replace(/[^a-z0-9\s-]/g, " ");
}

function searchDocs(query: string): SearchRecord[] {
  const normalized = normalizeSearch(query).trim();
  if (!normalized) return [];
  const terms = normalized.split(/\s+/).filter(Boolean);
  return searchRecords
    .map((record) => {
      const title = normalizeSearch(record.title);
      const description = normalizeSearch(record.description);
      const categoryName = normalizeSearch(record.category);
      const keywords = normalizeSearch(record.keywords.join(" "));
      const headings = normalizeSearch(record.headings.join(" "));
      const text = normalizeSearch(record.text);
      let score = 0;
      for (const term of terms) {
        if (!text.includes(term)) return { record, score: 0 };
        if (title.includes(term)) score += 14;
        if (description.includes(term)) score += 8;
        if (keywords.includes(term)) score += 10;
        if (headings.includes(term)) score += 5;
        if (categoryName.includes(term)) score += 3;
        score += Math.min(4, text.split(term).length - 1);
      }
      if (title.includes(normalized)) score += 18;
      return { record, score };
    })
    .filter((item) => item.score > 0)
    .sort((left, right) => right.score - left.score || left.record.title.localeCompare(right.record.title))
    .slice(0, 12)
    .map((item) => item.record);
}

function highlightedText(text: string, query: string): React.ReactNode {
  const terms = normalizeSearch(query).trim().split(/\s+/).filter(Boolean);
  if (!terms.length) return text;
  const escaped = terms.map((term) => term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|");
  const pattern = new RegExp(`(${escaped})`, "ig");
  return text.split(pattern).map((part, index) =>
    terms.includes(part.toLowerCase()) ? <mark key={`${part}-${index}`}>{part}</mark> : part
  );
}

function searchExcerpt(record: SearchRecord, query: string): string {
  const normalizedQuery = normalizeSearch(query).trim();
  const first = normalizedQuery.split(/\s+/)[0] ?? "";
  const index = record.text.toLowerCase().indexOf(first);
  if (index < 0) return record.description;
  const start = Math.max(0, index - 52);
  const end = Math.min(record.text.length, index + 136);
  return `${start > 0 ? "…" : ""}${record.text.slice(start, end)}${end < record.text.length ? "…" : ""}`;
}

function SearchDialog({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { navigate } = useRouter();
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const deferredQuery = useDeferredValue(query);
  const results = useMemo(() => {
    if (!deferredQuery.trim()) {
      return POPULAR_SLUGS.map((slug) => searchRecords.find((record) => record.slug === slug)).filter(Boolean) as SearchRecord[];
    }
    return searchDocs(deferredQuery);
  }, [deferredQuery]);

  useEffect(() => {
    if (!open) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.setTimeout(() => inputRef.current?.focus(), 0);
    return () => { document.body.style.overflow = previousOverflow; };
  }, [open]);

  useEffect(() => setSelected(0), [query, open]);

  if (!open) return null;

  function choose(record: SearchRecord) {
    navigate(`/docs/${record.slug}`);
    setQuery("");
    onClose();
  }

  return (
    <div className="docs-search-backdrop" onMouseDown={onClose}>
      <div
        className="docs-search-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="docs-search-title"
        onMouseDown={(event) => event.stopPropagation()}
        onKeyDown={(event) => {
          if (event.key === "Escape") onClose();
          if (event.key === "ArrowDown") {
            event.preventDefault();
            setSelected((value) => Math.min(Math.max(results.length - 1, 0), value + 1));
          }
          if (event.key === "ArrowUp") {
            event.preventDefault();
            setSelected((value) => Math.max(0, value - 1));
          }
          if (event.key === "Enter" && results[selected]) {
            event.preventDefault();
            choose(results[selected]);
          }
        }}
      >
        <h2 id="docs-search-title" className="sr-only">Search documentation</h2>
        <div className="docs-search-input-row">
          <Search size={19} aria-hidden="true" />
          <input
            ref={inputRef}
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search guides, GPU topics, APIs and billing"
            aria-label="Search documentation"
            autoComplete="off"
          />
          <button type="button" onClick={onClose} aria-label="Close search"><X size={17} /></button>
        </div>
        <div className="docs-search-meta">
          {query.trim() ? `${results.length} result${results.length === 1 ? "" : "s"}` : "Popular guides"}
          <span><kbd>Esc</kbd> to close · <kbd>↑</kbd><kbd>↓</kbd> to move · <kbd>Enter</kbd> to open</span>
        </div>
        <div className="docs-search-results" role="listbox" aria-label="Search results">
          {results.length === 0 ? (
            <div className="docs-search-empty">
              <CircleHelp size={22} aria-hidden="true" />
              <strong>No matching guide</strong>
              <p>Try a broader term such as GPU, SSH, invoice, VRAM or password.</p>
            </div>
          ) : (
            results.map((record, index) => (
              <button
                key={record.slug}
                type="button"
                role="option"
                aria-selected={index === selected}
                className={`docs-search-result${index === selected ? " is-selected" : ""}`}
                onMouseEnter={() => setSelected(index)}
                onClick={() => choose(record)}
              >
                <span className="docs-search-result-icon"><FileText size={17} aria-hidden="true" /></span>
                <span>
                  <strong>{highlightedText(record.title, query)}</strong>
                  <small>{record.category}</small>
                  <span>{highlightedText(searchExcerpt(record, query), query)}</span>
                </span>
                <ArrowRight size={16} aria-hidden="true" />
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
}

function DocsHeader({
  onOpenSearch,
  onOpenMenu,
}: {
  onOpenSearch: () => void;
  onOpenMenu: () => void;
}) {
  return (
    <header className="docs-header">
      <div className="docs-header-inner">
        <div className="docs-header-brand">
          <button type="button" className="icon-button docs-menu-button" onClick={onOpenMenu} aria-label="Open documentation navigation">
            <Menu size={19} />
          </button>
          <Logo />
          <span className="docs-header-divider" aria-hidden="true" />
          <Link to="/docs" className="docs-product-name">Documentation</Link>
        </div>
        <nav className="docs-header-links" aria-label="Coresome links">
          <Link to="/gpus">GPU Cloud</Link>
          <Link to="/apps">Apps</Link>
          <Link to="/pricing">Pricing</Link>
          <Link to="/status">Status</Link>
        </nav>
        <div className="docs-header-actions">
          <button type="button" className="docs-search-trigger"
            aria-keyshortcuts="Control+k Meta+k" onClick={onOpenSearch}>
            <Search size={16} aria-hidden="true" />
            <span>Search docs</span>
            <kbd aria-hidden="true"><Command size={11} />K</kbd>
          </button>
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}

function DocsSidebar({
  activeSlug,
  activeCategory,
  mobileOpen,
  onCloseMobile,
  onSearch,
}: {
  activeSlug: string;
  activeCategory: string;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  onSearch: () => void;
}) {
  const [openCategories, setOpenCategories] = useState<Set<string>>(() => new Set([activeCategory]));

  useEffect(() => {
    setOpenCategories((current) => {
      if (current.has(activeCategory)) return current;
      const next = new Set(current);
      next.add(activeCategory);
      return next;
    });
  }, [activeCategory]);

  function toggle(categoryId: string) {
    setOpenCategories((current) => {
      const next = new Set(current);
      if (next.has(categoryId)) next.delete(categoryId);
      else next.add(categoryId);
      return next;
    });
  }

  return (
    <>
      {mobileOpen && <button type="button" className="docs-sidebar-backdrop" aria-label="Close documentation navigation overlay" onClick={onCloseMobile} />}
      <aside className={`docs-sidebar${mobileOpen ? " is-mobile-open" : ""}`} aria-label="Documentation navigation">
        <div className="docs-sidebar-mobile-head">
          <strong>Documentation</strong>
          <button type="button" className="icon-button" onClick={onCloseMobile} aria-label="Close navigation"><X size={18} /></button>
        </div>
        <button type="button" className="docs-sidebar-search" onClick={onSearch}>
          <Search size={15} aria-hidden="true" /> Search documentation
        </button>
        <nav>
          {categories.map((category) => {
            const isOpen = openCategories.has(category.id);
            return (
              <section key={category.id} className="docs-sidebar-section">
                <button
                  type="button"
                  className="docs-sidebar-category"
                  aria-expanded={isOpen}
                  aria-controls={`docs-category-${category.id}`}
                  onClick={() => toggle(category.id)}
                >
                  <span>{category.title}</span>
                  {isOpen ? <ChevronDown size={15} aria-hidden="true" /> : <ChevronRight size={15} aria-hidden="true" />}
                </button>
                <div id={`docs-category-${category.id}`} className={`docs-sidebar-links${isOpen ? " is-open" : ""}`}>
                  {category.articles.map((article) => (
                    <Link
                      key={article.slug}
                      to={`/docs/${article.slug}`}
                      className={article.slug === activeSlug ? "is-active" : ""}
                      aria-current={article.slug === activeSlug ? "page" : undefined}
                      onClick={onCloseMobile}
                    >
                      {article.title}
                    </Link>
                  ))}
                </div>
              </section>
            );
          })}
        </nav>
        <div className="docs-sidebar-foot">
          <Link to="/contact"><CircleHelp size={15} aria-hidden="true" /> Contact support</Link>
          <Link to="/legal/en/shared-responsibility-security-policy"><BookOpen size={15} aria-hidden="true" /> Security &amp; trust</Link>
        </div>
      </aside>
    </>
  );
}

function TableOfContents({ headings, slug }: { headings: Heading[]; slug: string }) {
  const [activeId, setActiveId] = useState(headings[0]?.id ?? "");
  useEffect(() => {
    setActiveId(headings[0]?.id ?? "");
    if (!headings.length || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.filter((entry) => entry.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible[0]?.target.id) setActiveId(visible[0].target.id);
      },
      { rootMargin: "-96px 0px -68% 0px", threshold: [0, 1] }
    );
    headings.forEach((heading) => {
      const element = document.getElementById(heading.id);
      if (element) observer.observe(element);
    });
    return () => observer.disconnect();
  }, [headings, slug]);

  if (!headings.length) return null;
  return (
    <aside className="docs-toc" aria-label="On this page">
      <strong>On this page</strong>
      <nav>
        {headings.map((heading) => (
          <a
            key={heading.id}
            href={`#${heading.id}`}
            className={`${heading.level === 3 ? "is-subsection" : ""}${activeId === heading.id ? " is-active" : ""}`}
            aria-current={activeId === heading.id ? "location" : undefined}
          >
            {heading.text}
          </a>
        ))}
      </nav>
      <div className="docs-toc-help">
        <span>Need a hand?</span>
        <a href="mailto:support@coresome.eu">support@coresome.eu</a>
      </div>
    </aside>
  );
}

function setMeta(
  selector: string,
  attribute: "content" | "href",
  value: string,
  create: () => HTMLElement
): () => void {
  let element = document.head.querySelector<HTMLElement>(selector);
  let created = false;
  if (!element) {
    element = create();
    document.head.appendChild(element);
    created = true;
  }
  const previous = element.getAttribute(attribute);
  element.setAttribute(attribute, value);
  return () => {
    if (created) element?.remove();
    else if (previous === null) element?.removeAttribute(attribute);
    else element?.setAttribute(attribute, previous);
  };
}

function updateMetadata(article: Article | null, slug: string) {
  const cleanups: Array<() => void> = [];
  const previousTitle = document.title;
  const baseUrl = slug === generated.default_article
    ? "https://coresome.eu/docs"
    : slug
      ? `https://coresome.eu/docs/${slug}`
      : "https://coresome.eu/docs";
  const title = article
    ? `${article.title} | Coresome Documentation`
    : "Documentation page not found | Coresome Docs";
  const description = article?.description
    ?? "Browse the Coresome documentation for GPU compute, SSH, AI runtimes, billing and security.";
  document.title = title;
  cleanups.push(() => { document.title = previousTitle; });
  cleanups.push(setMeta(
    'meta[name="description"]', "content", description,
    () => { const meta = document.createElement("meta"); meta.setAttribute("name", "description"); return meta; }
  ));
  cleanups.push(setMeta(
    'meta[name="robots"]', "content", article ? "index,follow" : "noindex,nofollow",
    () => { const meta = document.createElement("meta"); meta.setAttribute("name", "robots"); return meta; }
  ));
  cleanups.push(setMeta(
    'link[rel="canonical"]', "href", baseUrl,
    () => { const link = document.createElement("link"); link.setAttribute("rel", "canonical"); return link; }
  ));
  const propertyValues: Array<[string, string]> = [
    ["og:title", title],
    ["og:description", description],
    ["og:url", baseUrl],
    ["og:type", "article"],
    ["twitter:title", title],
    ["twitter:description", description],
  ];
  propertyValues.forEach(([property, value]) => {
    cleanups.push(setMeta(
      `meta[property="${property}"],meta[name="${property}"]`, "content", value,
      () => { const meta = document.createElement("meta"); meta.setAttribute(property.startsWith("og:") ? "property" : "name", property); return meta; }
    ));
  });
  document.getElementById("coresome-techarticle-jsonld")?.remove();
  if (article) {
    const script = document.createElement("script");
    script.id = "coresome-techarticle-jsonld";
    script.type = "application/ld+json";
    script.textContent = JSON.stringify({
      "@context": "https://schema.org",
      "@type": "TechArticle",
      headline: article.title,
      description: article.description,
      articleSection: article.category_title,
      url: baseUrl,
      inLanguage: "en",
      publisher: {
        "@type": "Organization",
        name: "Coresome",
        url: "https://coresome.eu",
      },
    });
    document.head.appendChild(script);
    cleanups.push(() => script.remove());
  }
  return () => cleanups.reverse().forEach((cleanup) => cleanup());
}

export function DocsPortal({ pathname }: { pathname: string }) {
  const { navigate } = useRouter();
  const requestedSlug = pathname.replace(/^\/docs\/?/, "");
  const slug = requestedSlug || generated.default_article;
  const article = articleBySlug.get(slug) ?? null;
  const [searchOpen, setSearchOpen] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const hash = window.location.hash.replace(/^#/, "");
    if (pathname === "/docs" && hash && articleBySlug.has(hash)) {
      navigate(`/docs/${hash}`, { replace: true });
    }
  }, [navigate, pathname]);

  useEffect(() => {
    setMobileOpen(false);
    const hash = window.location.hash.replace(/^#/, "");
    if (!article) {
      window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
      return;
    }
    window.setTimeout(() => {
      if (hash) document.getElementById(hash)?.scrollIntoView({ block: "start" });
      else window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
    }, 0);
  }, [article, slug]);

  useEffect(() => updateMetadata(article, article?.slug ?? ""), [article]);

  const openSearch = useCallback(() => {
    setMobileOpen(false);
    setSearchOpen(true);
  }, []);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      const editing = Boolean(target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.tagName === "SELECT" || target.isContentEditable));
      if ((event.key.toLowerCase() === "k" && (event.metaKey || event.ctrlKey)) || (event.key === "/" && !editing)) {
        event.preventDefault();
        setSearchOpen(true);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const previous = article?.previous ? articleBySlug.get(article.previous) : undefined;
  const next = article?.next ? articleBySlug.get(article.next) : undefined;

  return (
    <div className="docs-portal">
      <DocsHeader onOpenSearch={openSearch} onOpenMenu={() => setMobileOpen(true)} />
      <SearchDialog open={searchOpen} onClose={() => setSearchOpen(false)} />
      {article ? (
        <div className="docs-layout">
          <DocsSidebar
            activeSlug={article.slug}
            activeCategory={article.category_id}
            mobileOpen={mobileOpen}
            onCloseMobile={() => setMobileOpen(false)}
            onSearch={openSearch}
          />
          <main className="docs-main" id="docs-main">
            <nav className="docs-breadcrumbs" aria-label="Breadcrumb">
              <Link to="/docs"><Home size={14} aria-hidden="true" /> Documentation</Link>
              <ChevronRight size={13} aria-hidden="true" />
              <span>{article.category_title}</span>
              <ChevronRight size={13} aria-hidden="true" />
              <span aria-current="page">{article.title}</span>
            </nav>
            <article className="docs-article">
              <header className="docs-article-head">
                <p className="docs-kicker">{article.category_title}</p>
                <h1>{article.title}</h1>
                <p className="docs-article-lead">{article.description}</p>
                <div className="docs-article-meta">
                  <span><BookOpen size={14} aria-hidden="true" /> {article.read_minutes} min read</span>
                  <span>English</span>
                  <button type="button" onClick={openSearch}><Search size={14} aria-hidden="true" /> Search docs</button>
                </div>
              </header>
              {article.headings.length > 1 && <details className="compact-contents" key={article.slug}>
                <summary>On this page</summary>
                {article.headings.filter(h => h.level === 2).map(h => <a key={h.id} href={`#${h.id}`}>{h.text}</a>)}
              </details>}
              <DocsMarkdown source={article.content} renderDynamic={(name) => <DocsDynamic name={name} />} />
              {(previous || next) && (
                <nav className="docs-pagination" aria-label="Previous and next articles">
                  {previous ? (
                    <Link to={`/docs/${previous.slug}`} className="docs-page-link docs-page-prev">
                      <span><ArrowLeft size={15} aria-hidden="true" /> Previous</span>
                      <strong>{previous.title}</strong>
                    </Link>
                  ) : <span />}
                  {next ? (
                    <Link to={`/docs/${next.slug}`} className="docs-page-link docs-page-next">
                      <span>Next <ArrowRight size={15} aria-hidden="true" /></span>
                      <strong>{next.title}</strong>
                    </Link>
                  ) : <span />}
                </nav>
              )}
              <div className="docs-feedback">
                <div>
                  <strong>Still stuck?</strong>
                  <p>Send the instance state, UTC time and non-sensitive error text to support.</p>
                </div>
                <Link to="/contact">Contact support</Link>
              </div>
            </article>
          </main>
          <TableOfContents headings={article.headings} slug={article.slug} />
        </div>
      ) : (
        <div className="docs-not-found-wrap">
          <main className="docs-not-found">
            <span className="docs-not-found-code">404</span>
            <h1>That documentation page does not exist.</h1>
            <p>The guide may have moved, or the address may contain a typo. Search the documentation or return to a supported starting point.</p>
            <div className="docs-not-found-actions">
              <button type="button" className="button button-primary button-md" onClick={openSearch}><Search size={16} aria-hidden="true" /> Search documentation</button>
              <Link to="/docs" className="button button-secondary button-md"><Home size={16} aria-hidden="true" /> Documentation home</Link>
            </div>
            <div className="docs-not-found-links">
              <Link to="/docs/quickstart">Quickstart</Link>
              <Link to="/docs/gpu-families">GPU families</Link>
              <Link to="/docs/public-ssh">Public SSH</Link>
              <Link to="/docs/billing-payments">Billing</Link>
            </div>
          </main>
        </div>
      )}
    </div>
  );
}
