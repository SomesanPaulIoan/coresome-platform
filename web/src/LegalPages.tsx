import React, { useMemo } from "react";
import { Badge, Notice, PageHeader } from "./components";
import { DocsMarkdown } from "./docs/DocsMarkdown";
import legalBundleData from "./legalBundle.generated.json";
import { Link } from "./router";

type LegalLanguage = "en" | "ro";

type LegalDocument = {
  id: string;
  slug: string;
  title: string;
  category: string;
  version: string;
  language: LegalLanguage;
  public_path: string;
  required_at_registration: boolean;
  required_at_checkout: boolean;
  content_sha256: string;
  body_markdown: string;
};

type LegalBundle = {
  package_id: string;
  package_version: string;
  publication_date: string;
  effective_date: string;
  company: {
    legal_name: string;
    tax_id: string;
    trade_registry_number: string;
    registered_office: string;
  };
  documents: LegalDocument[];
};

const bundle = legalBundleData as LegalBundle;
const documents = bundle.documents;

const LANGUAGE_LABELS: Record<LegalLanguage, string> = {
  en: "English",
  ro: "Română",
};

const CATEGORY_DESCRIPTIONS: Record<string, string> = {
  "Commercial Terms": "Contract scope, ownership, service lifecycle, liability and dispute rules.",
  "Payments and Refunds": "Credits, billing, invoices, refunds, withdrawal and compensation remedies.",
  "Acceptable Use": "Rules for lawful use, tenant isolation, infrastructure protection and enforcement.",
  "Privacy and Data Protection": "Controller roles, processing purposes, safeguards, retention and individual rights.",
  "Storage and Data Retention": "Workspace persistence, Stop and Terminate, backups, legal holds and deletion.",
  "Service Availability": "Measured availability objectives, incident handling and support routes.",
  "Security and Shared Responsibility": "Platform controls, customer duties and the shared-kernel GPU boundary.",
  "Promotions and Invitations": "Promotional grants, expiry, invitation terms and non-cash status.",
  "Legal and Consumer Information": "Verified company details, consumer notices, complaints and public authorities.",
};

function documentsFor(language: LegalLanguage): LegalDocument[] {
  return documents.filter((item) => item.language === language);
}

function groupedDocuments(language: LegalLanguage): Array<[string, LegalDocument[]]> {
  const grouped = new Map<string, LegalDocument[]>();
  for (const item of documentsFor(language)) {
    const current = grouped.get(item.category) ?? [];
    current.push(item);
    grouped.set(item.category, current);
  }
  return Array.from(grouped.entries());
}

function headingSlug(value: string): string {
  return value
    .normalize("NFKD")
    .replace(/[^a-zA-Z0-9\s-]/g, "")
    .trim()
    .toLowerCase()
    .replace(/[-\s]+/g, "-");
}

function tableOfContents(source: string): Array<{ id: string; label: string }> {
  const used = new Map<string, number>();
  const entries: Array<{ id: string; label: string }> = [];
  for (const line of source.split(/\r?\n/)) {
    const match = line.match(/^##\s+(.+?)\s*#*$/);
    if (!match) continue;
    const label = match[1].replace(/[\x60*_]/g, "").trim();
    const base = headingSlug(label) || "section-" + String(entries.length + 1);
    const seen = used.get(base) ?? 0;
    used.set(base, seen + 1);
    entries.push({
      id: seen === 0 ? base : base + "-" + String(seen + 1),
      label,
    });
  }
  return entries;
}

function LegalSidebar({
  language,
  activePath,
}: {
  language: LegalLanguage;
  activePath?: string;
}) {
  return (
    <aside className="legal-index card" aria-label="Legal documents">
      <p className="eyebrow">Document set</p>
      <h2>Coresome legal centre</h2>
      <Link className="legal-centre-link" to={"/legal-center?lang=" + language}>
        All legal documents
      </Link>
      <div className="legal-language-switch" role="group" aria-label="Legal document languages">
        {(Object.keys(LANGUAGE_LABELS) as LegalLanguage[]).map((item) => (
          <Link
            key={item}
            to={"/legal-center?lang=" + item}
            aria-current={item === language ? "true" : undefined}
          >
            {LANGUAGE_LABELS[item]}
          </Link>
        ))}
      </div>
      <nav aria-label="Published legal documents">
        {groupedDocuments(language).map(([category, items]) => (
          <div className="legal-index-group" key={category}>
            <span>{category}</span>
            {items.map((item) => (
              <Link
                key={item.public_path}
                className={activePath === item.public_path ? "is-active" : undefined}
                to={item.public_path}
                aria-current={activePath === item.public_path ? "page" : undefined}
              >
                {item.title}
              </Link>
            ))}
          </div>
        ))}
      </nav>
      <div className="legal-index-company">
        <strong>{bundle.company.legal_name}</strong>
        <small>
          CIF {bundle.company.tax_id} · Reg. Com. {bundle.company.trade_registry_number}
        </small>
      </div>
    </aside>
  );
}

function LanguageSwitch({
  language,
  slug,
}: {
  language: LegalLanguage;
  slug: string;
}) {
  return (
    <div className="legal-language-switch" role="group" aria-label="Document language">
      {(Object.keys(LANGUAGE_LABELS) as LegalLanguage[]).map((item) => (
        <Link
          key={item}
          to={"/legal/" + item + "/" + slug}
          lang={item}
          hrefLang={item}
          aria-current={item === language ? "true" : undefined}
        >
          {LANGUAGE_LABELS[item]}
        </Link>
      ))}
    </div>
  );
}

export function LegalCenterPage({ language = "en" }: { language?: LegalLanguage }) {
  const groups = groupedDocuments(language);
  return (
    <main className="page legal-page">
      <div className="container legal-center">
        <PageHeader
          eyebrow={language === "ro" ? "Centrul juridic" : "Legal Centre"}
          title={language === "ro" ? "Cadrul juridic Coresome" : "Coresome legal framework"}
          description={
            language === "ro"
              ? "Toate documentele contractuale, de facturare, confidențialitate și securitate aprobate, cu versiune și dată de aplicare."
              : "Every approved contractual, billing, privacy and security document with its version, publication date and effective date."
          }
          actions={<Badge tone="green">Version {bundle.package_version}</Badge>}
        />
        <Notice tone="info" title="Approved and active legal framework">
          Framework <code>{bundle.package_version}</code> was published on{" "}
          <strong>{bundle.publication_date}</strong> and became effective on{" "}
          <strong>{bundle.effective_date}</strong>. The English and Romanian
          versions are public without an account. Historical acceptance records
          and earlier contractual versions remain preserved.
        </Notice>
        <div
          className="legal-language-switch legal-center-language-switch"
          role="group"
          aria-label="Legal Centre language"
        >
          <Link to="/legal-center?lang=en" lang="en" aria-current={language === "en" ? "true" : undefined}>
            English
          </Link>
          <Link to="/legal-center?lang=ro" lang="ro" aria-current={language === "ro" ? "true" : undefined}>
            Română
          </Link>
        </div>
        <div className="legal-center-grid">
          {groups.map(([category, items], index) => (
            <section className="card legal-center-card" key={category}>
              <div className="legal-center-number">{String(index + 1).padStart(2, "0")}</div>
              <div>
                <h2>{category}</h2>
                <p>{CATEGORY_DESCRIPTIONS[category] ?? "Approved Coresome legal document."}</p>
                <div className="legal-center-links">
                  {items.map((item) => (
                    <Link key={item.public_path} to={item.public_path} lang={item.language}>
                      <strong>{item.title}</strong>
                      <span>
                        {item.required_at_registration
                          ? "Required at registration · "
                          : item.required_at_checkout
                            ? "Incorporated at checkout · "
                            : ""}
                        Version {item.version}
                      </span>
                    </Link>
                  ))}
                </div>
              </div>
            </section>
          ))}
        </div>
        <section className="card legal-center-transparency">
          <div>
            <p className="eyebrow">Version transparency</p>
            <h2>Active legal framework</h2>
          </div>
          <div>
            <p>
              The active framework is <code>{bundle.package_version}</code>, effective{" "}
              {bundle.effective_date}. It contains 15 documents in English and
              Romanian. Existing accounts retain their historical acceptances
              and can review the new versions in the{" "}
              <Link to="/dashboard/legal">legal account centre</Link>.
            </p>
            <p>
              Operated by {bundle.company.legal_name}, CIF {bundle.company.tax_id},
              Reg. Com. {bundle.company.trade_registry_number},{" "}
              {bundle.company.registered_office}.
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}

export function LegalDocumentPage({
  language,
  slug,
}: {
  language: LegalLanguage;
  slug: string;
}) {
  const document = documents.find(
    (item) => item.language === language && item.slug === slug,
  );
  const toc = useMemo(
    () => tableOfContents(document?.body_markdown ?? ""),
    [document?.body_markdown],
  );
  const body = useMemo(
    () => (document?.body_markdown ?? "").replace(/^#\s+.+\r?\n+/, ""),
    [document?.body_markdown],
  );
  if (!document) {
    return (
      <main className="page legal-page">
        <div className="container legal-layout">
          <LegalSidebar language={language} />
          <article className="legal-document">
            <Notice tone="danger" title="Legal document unavailable">
              This approved document is not part of {bundle.package_version}.
            </Notice>
          </article>
        </div>
      </main>
    );
  }
  return (
    <main className="page legal-page">
      <div className="container legal-layout">
        <LegalSidebar language={language} activePath={document.public_path} />
        <article className="legal-document" lang={language}>
          <PageHeader
            eyebrow={document.category}
            title={document.title}
            description={bundle.company.legal_name + " · " + bundle.package_version + " · Effective " + bundle.effective_date}
            actions={<Badge tone="green">Active</Badge>}
          />
          <LanguageSwitch language={language} slug={slug} />
          <Notice tone="info" title="Published legal document">
            Version <code>{document.version}</code>, published {bundle.publication_date}
            and effective {bundle.effective_date}. This document is publicly
            accessible without an account and forms part of the approved Coresome
            legal framework.
          </Notice>
          {toc.length > 0 && (
            <nav className="legal-toc card" aria-label="Contents of this document">
              <p className="eyebrow">On this page</p>
              {toc.map((item) => (
                <a key={item.id} href={"#" + item.id}>{item.label}</a>
              ))}
            </nav>
          )}
          <div className="prose legal-prose">
            <DocsMarkdown source={body} renderDynamic={() => null} />
          </div>
          <div className="legal-document-foot">
            <p>Document version: <code>{document.version}</code></p>
            <p>
              Operating company: {bundle.company.legal_name}, CIF {bundle.company.tax_id},{" "}
              {bundle.company.registered_office}.
            </p>
            <p>
              Integrity SHA-256: <code>{document.content_sha256.slice(0, 16)}…</code>
            </p>
          </div>
        </article>
      </div>
    </main>
  );
}

export function TermsPage() {
  return <LegalDocumentPage language="en" slug="terms" />;
}

export function PrivacyPage() {
  return <LegalDocumentPage language="en" slug="privacy" />;
}

export function AcceptableUsePolicyPage() {
  return <LegalDocumentPage language="en" slug="acceptable-use" />;
}

export function PaymentCreditPolicyPage() {
  return <LegalDocumentPage language="en" slug="payment-billing-credit-policy" />;
}

export function RefundPolicyPage() {
  return <LegalDocumentPage language="en" slug="refund-service-compensation-policy" />;
}

export function StorageRetentionPolicyPage() {
  return <LegalDocumentPage language="en" slug="storage-retention-deletion-policy" />;
}

export function SecuritySharedResponsibilityPage() {
  return <LegalDocumentPage language="en" slug="shared-responsibility-security-policy" />;
}

export function LegalCompanyPage() {
  return <LegalDocumentPage language="en" slug="legal-notice-consumer-information" />;
}
