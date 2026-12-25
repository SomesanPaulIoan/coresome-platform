# Coresome Documentation Contribution Guide

The public portal is source-controlled, built into the production web bundle and tested as part of the frontend release. Documentation changes are ordinary engineering changes with an accuracy and public-boundary review.

## Repository layout

| Path | Purpose |
| --- | --- |
| `web/src/docs/manifest.json` | Category and article inventory, order, description, read time and keywords |
| `web/src/docs/content/<slug>.md` | Public Markdown source |
| `web/src/docs/generated.json` | Generated searchable article records; do not edit by hand |
| `web/src/docs/search-index.json` | Generated browser search index; do not edit by hand |
| `web/src/docs/DocsPortal.tsx` | Public route shell, search, navigation, TOC and metadata |
| `web/src/docs/DocsMarkdown.tsx` | Safe Markdown renderer, code blocks, tabs and callouts |
| `web/src/docs/DocsDynamic.tsx` | Live pricing, calculator, catalog, architecture and status components |
| `web/public/docs/` | Public screenshots and diagrams |
| `web/public/sitemap.xml` and `robots.txt` | Generated public discovery metadata |
| `scripts/docs/build_docs.py` | Validation, content boundary scan and artifact generation |
| `scripts/docs/validate_docs.py` | Generated inventory, search, assets and sitemap checks |
| `scripts/docs/validate_examples.py` | Syntax validation for common fenced code examples |
| `docs/internal/` | Private engineering handbook and operations index |
| `docs/DOCUMENTATION_STYLE_GUIDE.md` | Writing, claim and terminology standard |

## Add or change a public article

1. Add or update the article entry in `web/src/docs/manifest.json`. Use a stable lowercase slug and an explicit search description and keywords.
2. Create `web/src/docs/content/<slug>.md`. The first line must be exactly `# <manifest title>`.
3. Use `##` for main sections and `###` for procedural subsections. The renderer derives stable anchors from the heading text and the build validates duplicates.
4. Put internal links under `/docs/<slug>` or `#anchor`. Do not link to a heading that does not exist.
5. Keep support and billing contacts limited to the public `support@`, `billing@`, `contact@` or `noreply@coresome.eu` mailboxes as appropriate.
6. Run the build and validators before opening a pull request.

Example manifest entry:

```json
{
  "slug": "new-guide",
  "title": "New guide",
  "description": "A direct description of the task this guide completes.",
  "read_minutes": 8,
  "keywords": ["topic", "task", "gpu"]
}
```

The build currently expects 38 articles. When the manifest changes, update the expected inventory in `scripts/docs/validate_docs.py` and `web/e2e/phase8-docs.mjs` in the same change.

## Markdown syntax supported by the renderer

The renderer handles headings, paragraphs, ordered and unordered lists, tables, images, blockquotes, fenced code, inline code, bold/italic text and internal/external links. It does not interpret arbitrary HTML and does not use `dangerouslySetInnerHTML`.

Fenced code:

```text
~~~bash
command --example
~~~
```

Note, tip and warning callouts:

```text
:::warning Review before continuing
Short explanation.
:::end
```

Language tabs:

```text
:::tabs
::tab cURL
~~~bash
curl -fsS https://coresome.eu/api/v1/public/pricing
~~~
::endtab
::tab Python
~~~python
import urllib.request
~~~
::endtab
::endtabs
```

Dynamic data directives are on their own line and have no closing marker:

```text
:::pricing-table
:::pricing-calculator
:::model-catalog
:::architecture-diagram
:::platform-status
```

Do not hardcode a table that duplicates the output of a dynamic directive. Add a new directive in `DocsMarkdown.tsx` and a component in `DocsDynamic.tsx` when an authoritative data source needs to be presented.

## Public content boundary

`scripts/docs/build_docs.py` blocks retired funding terms, internal phase labels, private network names/addresses, private API paths, the owner's customer email, unrelated service names and secret-like tokens in public Markdown.

Before adding a term to the allowlist, determine whether it belongs in the public documentation. Internal operational material belongs in `docs/internal/`, a linked runbook under `docs/`, or a private code comment. Internal material named outside `web/src/docs` is not automatically safe: the frontend bundle must still be inspected for public leakage.

The browser test also scans the rendered public pages and confirms that internal labels returned by a public API are sanitized before display.

## Build and validation commands

From the repository root:

```bash
python3 scripts/docs/build_docs.py
python3 scripts/docs/validate_docs.py
python3 scripts/docs/validate_examples.py
python3 scripts/docs/validate_repository_docs.py
python3 scripts/legal/validate_legal_package.py
npm --prefix web run docs:validate
npm --prefix web run build
npm --prefix web run test:phase8-docs
```

`npm run build` in `web/` runs the docs generator through `prebuild`. The generated JSON and sitemap are committed so a reviewer can see the exact public inventory and metadata.

The legal-centre browser suite expects a local preview of the built commercial bundle on port 4173. Start `npm --prefix web run preview -- --host 127.0.0.1 --port 4173`, then run `npm --prefix web run test:legal-center` in a second terminal.

The validation checks cover:

- manifest structure, unique slugs and required metadata;
- exact article title/heading match and minimum body length;
- forbidden public terms and secret-like patterns;
- duplicate heading anchors and internal documentation links;
- generated search records and documentation images;
- sitemap uniqueness and coverage of all manifest articles;
- syntax parsing for Python, JSON, Bash and JavaScript examples where the environment supports it;
- route count, metadata, search, copy, tabs, pricing/model rendering, themes, mobile navigation, 404 and console errors in the browser;
- relative links in tracked Markdown, top-level public-content boundaries and Mermaid fences.

When `mmdc` is available, run `python3 scripts/docs/validate_repository_docs.py --check-mermaid --check-external` to render top-level Mermaid diagrams and verify external links.

The example validator cannot execute or prove interactive services, GPU commands, provider flows or shell commands that require production credentials. The article owner must test those workflows in an approved environment and record the result. Never mark an untested GPU or payment workflow as live-validated.

## Screenshot and diagram refreshes

1. Capture from a production or production-built bundle with no real customer data.
2. Use the current light/dark theme and viewport described in the filename.
3. Crop to the relevant interface; keep filenames stable when possible.
4. Place public assets under `web/public/docs/screenshots/` and original diagrams under `web/public/docs/diagrams/`.
5. Update the article image alt text, the phase evidence record and the report inventory.
6. Delete unused screenshots in a focused change only after checking that no article or report references them.

## Updating private engineering documentation

Private engineering changes update:

- the owning section of `docs/internal/ENGINEERING_HANDBOOK.md`;
- the corresponding procedure in `docs/internal/OPERATIONS_INDEX.md`;
- the accountable owner or review cadence in `docs/internal/OWNERSHIP_AND_MAINTENANCE.md` when responsibility changes;
- any provider or security runbook linked from those pages.

Run the relevant deployment, database, billing, security or host qualification tests even though the public portal test does not exercise private infrastructure. Link to the evidence from the phase report.

## Pull request and release checklist

- [ ] The feature behavior, current limitations and affected customer workflow match the documentation.
- [ ] Every changed manifest entry has the corresponding content file, first heading and internal links.
- [ ] Dynamic prices/models/status come from authoritative data instead of duplicated constants.
- [ ] Public prose contains no internal phase labels, operational secrets, private addresses, customer data or retired funding terminology.
- [ ] Screenshots and diagrams are current, sanitized and referenced.
- [ ] Public and private handbook sections point to the correct owner and evidence.
- [ ] `npm --prefix web run docs:validate` passes.
- [ ] TypeScript, commercial/workspace production builds and relevant backend tests pass.
- [ ] `npm --prefix web run test:phase8-docs` passes when the portal or routes change.
- [ ] Any unexecuted GPU, provider, e-Factura or external-review check is recorded as unexecuted rather than implied by a green build.

The browser test uses mocked public APIs to make pricing, model and status states deterministic. Production smoke validation after deployment must separately confirm the live API-backed pages and their HTTP/TLS responses.
