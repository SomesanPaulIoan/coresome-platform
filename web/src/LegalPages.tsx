import React from "react";
import { Badge, Notice, PageHeader } from "./components";
import { Link } from "./router";


const LEGAL_VERSION = "commercial-2026-12-24";

const COMPANY = {
  name: "ZECE LA GRILE S.R.L.",
  taxId: "53193948",
  registry: "J2025100876005",
  address: "Str. Împăratul Traian nr. 27, Mun. Bistrița, Județul Bistrița-Năsăud, România",
  vat: "Not registered for standard Romanian VAT; confirmed by the owner on 24 December 2026 and consistent with the public ANAF record checked on 20 December 2026.",
};

const LEGAL_NAVIGATION = [
  {
    label: "Commercial terms",
    links: [["/terms", "Terms and Conditions"]],
  },
  {
    label: "Payments and refunds",
    links: [
      ["/payment-credit-policy", "Payment and Credit Policy"],
      ["/refund-policy", "Refund Policy"],
    ],
  },
  {
    label: "Privacy and data protection",
    links: [["/privacy", "Privacy Policy"]],
  },
  {
    label: "Acceptable use",
    links: [["/acceptable-use", "Acceptable Use Policy"]],
  },
  {
    label: "Security and shared responsibility",
    links: [
      ["/security-shared-responsibility", "Security and Shared Responsibility"],
      ["/docs/responsible-disclosure", "Responsible disclosure"],
    ],
  },
  {
    label: "Service availability",
    links: [
      ["/docs/support", "Support and availability"],
      ["/status", "Service status"],
    ],
  },
  {
    label: "Storage and data retention",
    links: [["/storage-retention-policy", "Storage Retention and Deletion Policy"]],
  },
  {
    label: "Promotions and invitations",
    links: [["/docs/promotional-credits", "Promotional credit guidance"]],
  },
  {
    label: "Legal and consumer information",
    links: [["/legal", "Legal company information"]],
  },
] as const;

const LEGAL_CENTER_GROUPS = [
  {
    title: "Commercial terms",
    description: "The contract, account scope and verified operating-company identity.",
    links: [
      ["/terms", "Terms and Conditions", "Scope, account use, payments, storage, liability and governing law"],
    ],
  },
  {
    title: "Payments and refunds",
    description: "USD service credits, checkout currency, usage charging, reversals and mandatory rights.",
    links: [
      ["/payment-credit-policy", "Payment and Credit Policy", "Credits, immutable quotes, metering, balances and billing history"],
      ["/refund-policy", "Refund Policy", "Duplicate payments, chargebacks, corrections and statutory remedies"],
    ],
  },
  {
    title: "Privacy and data protection",
    description: "Account, billing and security data processing, recipients, retention and individual rights.",
    links: [
      ["/privacy", "Privacy Policy", "Controller, data categories, purposes, recipients, retention and rights"],
    ],
  },
  {
    title: "Acceptable use",
    description: "Rules protecting tenant isolation, infrastructure, third parties and lawful workloads.",
    links: [
      ["/acceptable-use", "Acceptable Use Policy", "Prohibited conduct, resource rules, enforcement and review"],
    ],
  },
  {
    title: "Security and shared responsibility",
    description: "Measured platform controls, customer duties and the shared-kernel and NVIDIA trust boundary.",
    links: [
      ["/security-shared-responsibility", "Security and Shared Responsibility", "Container controls, residual risks, sanitization limits and evidence"],
      ["/docs/responsible-disclosure", "Responsible disclosure", "Safe vulnerability reporting and research boundaries"],
    ],
  },
  {
    title: "Service availability",
    description: "Operational status and support guidance. No numerical uptime SLA is currently offered.",
    links: [
      ["/docs/support", "Support and availability", "Contact routes, diagnostics and support scope"],
      ["/status", "Service status", "Current published service status"],
    ],
  },
  {
    title: "Storage and data retention",
    description: "Active compute storage, encrypted Stop retention, permanent termination and backup limits.",
    links: [
      ["/storage-retention-policy", "Storage Retention and Deletion Policy", "Stop, Start, Terminate, unpaid balances, backups and legal holds"],
    ],
  },
  {
    title: "Promotions and invitations",
    description: "Invitation-only onboarding and separate promotional credit guidance.",
    links: [
      ["/docs/promotional-credits", "Promotional credit guidance", "Invitation, expiry, priority and non-transferability"],
    ],
  },
  {
    title: "Legal and consumer information",
    description: "Verified operating identity, official contacts and statutory consumer protections.",
    links: [
      ["/legal", "Legal company information", "Verified entity, registration, registered office, VAT status and contacts"],
      ["/withdraw", "Consumer withdrawal", "Online statutory withdrawal function and durable receipt"],
      ["/terms", "Mandatory rights and legal notices", "Governing law, complaint route and preserved consumer rights"],
    ],
  },
] as const;

function legalText(node: React.ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(legalText).join("");
  if (React.isValidElement<{ children?: React.ReactNode }>(node)) {
    return legalText(node.props.children);
  }
  return "";
}

function legalSlug(value: string): string {
  return value
    .normalize("NFKD")
    .replace(/[^a-zA-Z0-9\s-]/g, "")
    .trim()
    .toLowerCase()
    .replace(/[-\s]+/g, "-");
}

function prepareLegalContent(children: React.ReactNode) {
  const sections: Array<{ id: string; label: string }> = [];
  const content = React.Children.map(children, (child) => {
    if (!React.isValidElement<{ id?: string; children?: React.ReactNode }>(child) || child.type !== "h2") {
      return child;
    }
    const label = legalText(child.props.children).trim();
    const id = legalSlug(label) || `section-${sections.length + 1}`;
    sections.push({ id, label });
    return React.cloneElement(child, { id });
  });
  return { content, sections };
}

function LegalShell({
  eyebrow,
  title,
  description,
  children,
}: {
  eyebrow: string;
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  const prepared = prepareLegalContent(children);
  return (
    <main className="page legal-page">
      <div className="container legal-layout">
        <aside className="legal-index card" aria-label="Legal documents">
          <p className="eyebrow">Document set</p>
          <h2>Coresome legal centre</h2>
          <Link className="legal-centre-link" to="/legal-center">All legal documents</Link>
          <nav aria-label="Published legal policies">
            {LEGAL_NAVIGATION.map((group) => (
              <div className="legal-index-group" key={group.label}>
                <span>{group.label}</span>
                {group.links.map(([to, label]) => (
                  <Link key={to} to={to}>{label}</Link>
                ))}
              </div>
            ))}
          </nav>
          <div className="legal-index-company">
            <strong>{COMPANY.name}</strong>
            <small>CIF {COMPANY.taxId} · Reg. Com. {COMPANY.registry}</small>
          </div>
        </aside>
        <article className="legal-document">
          <PageHeader
            eyebrow={eyebrow}
            title={title}
            description={description}
            actions={<Badge tone="green">Commercial payments</Badge>}
          />
          <Notice tone="info" title="Commercial payment terms">
            Version <code>{LEGAL_VERSION}</code> applies to approved Coresome
            accounts using an active billing category. Checkout applies the
            active tax policy for the selected billing profile and currency.
            Public registration remains invitation-only.
          </Notice>
          {prepared.sections.length > 0 && (
            <nav className="legal-toc card" aria-label="Contents of this document">
              <p className="eyebrow">On this page</p>
              {prepared.sections.map((section) => (
                <a key={section.id} href={`#${section.id}`}>{section.label}</a>
              ))}
            </nav>
          )}
          <div className="prose legal-prose">{prepared.content}</div>
          <div className="legal-document-foot">
            <p>Document version: <code>{LEGAL_VERSION}</code></p>
            <p>Operating company: {COMPANY.name}, CIF {COMPANY.taxId}, {COMPANY.address}.</p>
          </div>
        </article>
      </div>
    </main>
  );
}

export function LegalCenterPage() {
  return (
    <main className="page legal-page">
      <div className="container legal-center">
        <PageHeader
          eyebrow="Legal Centre"
          title="Coresome legal framework"
          description="Find the currently published terms, payment rules, privacy commitments, security boundaries and company information in one place."
          actions={<Badge tone="green">Version {LEGAL_VERSION}</Badge>}
        />
        <Notice tone="info" title="Published documents and versions">
          Every page below displays the binding document version and operating
          company. The version applies to approved Coresome accounts using an
          active billing category. Checkout applies the active tax policy for
          the selected billing profile and currency.
        </Notice>
        <div className="legal-center-grid">
          {LEGAL_CENTER_GROUPS.map((group, index) => (
            <section className="card legal-center-card" key={group.title}>
              <div className="legal-center-number">0{index + 1}</div>
              <div>
                <h2>{group.title}</h2>
                <p>{group.description}</p>
                <div className="legal-center-links">
                  {group.links.map(([to, label, detail]) => (
                    <Link key={to} to={to}>
                      <strong>{label}</strong>
                      <span>{detail}</span>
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
            <h2>Current published baseline</h2>
          </div>
          <div>
            <p>
              The published baseline is <code>{LEGAL_VERSION}</code>. Material
              contract changes require a new version and renewed acceptance
              where applicable. Historical agreements are not rewritten
              retroactively.
            </p>
            <p>
              Read the <Link to="/legal">verified company information</Link> or
              contact <a href="mailto:support@coresome.eu">support@coresome.eu</a>{" "}
              for account, legal or accessibility help. Never send passwords,
              private keys or payment-card details.
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}

export function TermsPage() {
  return (
    <LegalShell eyebrow="Commercial terms" title="Terms and Conditions" description="Contractual terms for Coresome GPU compute, prepaid service credits, billing and approved customer accounts.">
      <h2>1. Contracting party and scope</h2>
      <p>Coresome services are operated by {COMPANY.name}. These terms describe GPU compute, applications, encrypted local storage, browser workspace access and prepaid USD service credits made available to approved accounts. Registration and infrastructure access are invitation-only and require approval.</p>
      <h2>2. Accounts and authorization</h2>
      <p>Customers must provide accurate account and billing information, protect authentication credentials, and use only resources assigned to their account. Coresome may suspend access for security, payment, legal or abuse reasons. Suspension or Stop does not by itself delete retained customer storage.</p>
      <h2>3. Prepaid service credits</h2>
      <p>Paid balances are prepaid USD service credits. Only paid credits funded through verified payments and active promotional credits granted through an approved invitation can fund workloads. They are non-transferable, are not a bank deposit or general-purpose payment account, and may be used only for eligible Coresome services. Published GPU rates remain fixed for each deployment&apos;s accepted pricing snapshot; additional SSD and stopped-storage charges follow the accepted policy.</p>
      <h2>4. Payments, taxes and invoices</h2>
      <p>Payments are processed by Revolut Hosted Checkout. The final payment currency, amount, taxes and applicable exchange-rate snapshot are displayed before redirecting to Revolut. Romanian billing profiles pay and receive invoices in RON using the official BNR USD/RON publication; billing profiles outside Romania use USD for payment and invoicing. The seller is {COMPANY.name}, CIF {COMPANY.taxId}, using the dedicated SmartBill <code>CORE</code> series. Checkout is available only for an approved account and a billing category with an active, verified fiscal treatment.</p>
      <h2>5. Customer workloads and acceptable use</h2>
      <p>The <Link to="/acceptable-use">Acceptable Use Policy</Link> forms part of these terms. Customers retain responsibility for their code, datasets, models, third-party licences and outputs. Customers must not attempt to escape a container, access host or tenant resources, misuse credentials, or interfere with mining, scheduling or measurement systems.</p>
      <h2>6. Storage, Stop and termination</h2>
      <p>Stop releases GPU, CPU, RAM and compute ports while retaining the encrypted workspace under the <Link to="/storage-retention-policy">Storage Retention and Deletion Policy</Link>. Termination requires explicit acknowledgement and permanently removes the selected instance&apos;s workspace. Customers must download any required files before termination.</p>
      <h2>7. Availability and security boundaries</h2>
      <p>No service-level, availability, hardware-sanitization or independent-certification guarantee is offered unless separately agreed in writing. The platform uses Docker containers sharing the host kernel and NVIDIA driver trust boundary. Security controls and residual risks are described in the <Link to="/security-shared-responsibility">Security and Shared Responsibility</Link> document.</p>
      <h2>8. Suspension, refunds and disputes</h2>
      <p>Unpaid, reversed or disputed balances may restrict new deployments and cause running compute to stop. Refunds and corrections are governed by the <Link to="/refund-policy">Refund Policy</Link> and applicable mandatory law. Customer files are not automatically deleted merely because a GPU balance reaches zero.</p>
      <h2>9. Changes, governing law and account scope</h2>
      <p>Material changes require a new document version and renewed acceptance where legally required. Coresome remains invitation-only and access requires approval. These terms do not remove mandatory rights available under applicable Romanian law.</p>
    </LegalShell>
  );
}

export function PrivacyPage() {
  return (
    <LegalShell eyebrow="Data protection" title="Privacy Policy" description="How Coresome processes account, billing, security and infrastructure metadata for approved customers.">
      <h2>1. Controller</h2>
      <p>{COMPANY.name}, registered at {COMPANY.address}, controls Coresome account and billing data. Privacy, billing and account requests may be sent to <code>support@coresome.eu</code> or <code>billing@coresome.eu</code>.</p>
      <h2>2. Data we process</h2>
      <ul><li>Account identity, authentication state, SSH public keys, preferences, approvals and support communications.</li><li>Billing profile, company identifiers, tax identifiers, payment status, invoices and billing records.</li><li>Infrastructure usage, GPU/CPU/RAM/storage reservations, billing intervals, deployment status and service audit events.</li><li>Security metadata such as hashed network addresses, session hashes, timestamps, user-agent strings and administrative audit records.</li></ul>
      <h2>3. Data we do not collect</h2>
      <p>Coresome does not collect or store card numbers, card security codes or Revolut login credentials. Card payment data is entered on Revolut hosted checkout. Browser terminal input/output, pasted content and customer file contents are not recorded by the browser gateway. Customer workload data remains in encrypted local storage on the selected rig.</p>
      <h2>4. Purposes and legal bases</h2>
      <p>Data is used to provide the contracted service, authenticate users, prevent fraud and abuse, maintain security, reconcile payments and usage, issue invoices, meet accounting obligations and communicate about incidents. Processing is based on the customer contract, steps requested before contracting, legal obligations, legitimate security interests and any consent separately requested for optional communications. Records are retained only as required for service, accounting, security and dispute handling.</p>
      <h2>5. Processors and recipients</h2>
      <p>Coresome uses Revolut for hosted payments, SmartBill for <code>CORE</code> invoicing, the official BNR XML service for the published USD/RON reference rate, Purelymail for transactional email and infrastructure providers hosting Coresome services. Customer payment-card data is entered only on Revolut.</p>
      <h2>6. Retention and security</h2>
      <p>Financial and audit records are retained as required for accounting and dispute handling. Customer workspace files are retained while the instance exists, including during Stop, and are destroyed on permanent termination unless a separate legal hold applies. Access is restricted through service isolation, private infrastructure networking, role-protected browser administration, administrator MFA and audit logging.</p>
      <h2>7. Customer choices and rights</h2>
      <p>Customers may request access, correction, export or deletion of eligible personal data through the authenticated support channel. Some financial and security records must be retained for statutory periods or legal claims. Unrestricted public registration remains disabled.</p>
    </LegalShell>
  );
}

export function AcceptableUsePolicyPage() {
  return (
    <LegalShell eyebrow="Customer conduct" title="Acceptable Use Policy" description="Rules that protect Coresome infrastructure, other customers, third-party systems and lawful use of the service.">
      <h2>Prohibited activity</h2>
      <p>Customers must not use Coresome resources for unlawful content or transactions, malware, credential theft, phishing, unauthorized access, denial-of-service, spam, exploitation of minors, harassment, infringement, or attempts to bypass export, sanctions or platform controls.</p>
      <h2>Isolation and infrastructure protection</h2>
      <p>Customers must not probe or attack the host kernel, Docker daemon, NVIDIA driver, control plane, scheduler, gateway, registry, database, mining units, neighboring containers or other accounts. Attempts to access loopback, private networks, metadata services, host devices or another tenant are prohibited. Container escape attempts, privilege escalation, covert persistence and credential sharing must be reported.</p>
      <h2>Applications and models</h2>
      <p>Customers must comply with applicable licences for software, datasets, model weights and generated media. Do not present generated content as independently verified or use an unapproved application to expose a public listener. Browser/Jupyter and model-serving services must remain on their approved private interfaces.</p>
      <h2>Resource and network abuse</h2>
      <p>Customers must not interfere with telemetry, accounting, CDI UUID assignment, nftables rate enforcement, power limits or mining fallback. Internet access is limited to approved DNS, HTTP and HTTPS egress. Abuse controls create audited warnings and may restrict service, but do not silently release paid resource ownership.</p>
      <h2>Enforcement</h2>
      <p>Coresome may quarantine a resource, revoke access grants, suspend an account or preserve evidence when necessary to stop harm. Emergency action may be immediate. Customers receive a support path to request review under these terms and applicable mandatory law.</p>
    </LegalShell>
  );
}

export function PaymentCreditPolicyPage() {
  return (
    <LegalShell eyebrow="Wallet policy" title="Payment and Credit Policy" description="How USD service credits, checkout currencies, usage charges and low-balance protection operate in Coresome.">
      <h2>Credit purpose</h2>
      <p>Customers purchase prepaid USD-denominated Coresome service credits. Credits are non-transferable, have no standalone cash value, and may be applied only to eligible GPU compute, AI application execution, additional local SSD and retained encrypted storage.</p>
      <h2>Checkout currency</h2>
      <p>You select a USD credit amount and a saved billing profile. Romanian profiles are quoted and paid in RON using the official BNR USD/RON reference rate published at curs.bnr.ro. Profiles outside Romania are quoted and paid in USD without a RON conversion. Coresome credits the purchased USD amount only after the provider and server-side payment records have been verified. A billing profile whose fiscal category is not active cannot proceed to payment.</p>
      <h2>Immutable quotes</h2>
      <p>A payment order fixes the requested credit amount, checkout currency, subtotal, tax treatment, final amount, BNR publication date and rate. Later exchange-rate or tax-policy changes do not modify an existing order. If no valid official BNR publication or verified cache is available, new Romanian quotes are disabled.</p>
      <h2>Usage and storage</h2>
      <p>Running charges follow the accepted pricing snapshot. Each allocated GPU includes 20 GiB of local SSD while running. Additional SSD is charged at $0.03 per GiB per 720-hour month. After Stop, GPU, CPU and RAM are released; the entire reserved SSD is charged at the same storage rate until Start or termination.</p>
      <h2>Balance protection</h2>
      <p>Deployment checks require the configured minimum credit reserve before starting compute. Open usage is reconciled against the ledger. When available credit reaches zero, Coresome requests a controlled compute stop while preserving encrypted files. Low-balance and billing notices are sent through the configured Purelymail identities.</p>
      <h2>Ledger integrity</h2>
      <p>Paid balances and promotional credits are accounted for separately with exact monetary precision. Purchases, GPU usage, storage usage, promotional grants, adjustments, refunds, chargebacks, corrections and reversals are recorded as distinct transactions so duplicate processing can be prevented.</p>
    </LegalShell>
  );
}

export function RefundPolicyPage() {
  return (
    <LegalShell eyebrow="Credits and reversals" title="Refund Policy" description="Handling for unused credits, duplicate payments, reversals and chargebacks.">
      <h2>Unused purchased credits</h2>
      <p>A cash refund for unused service credits is not automatic. Any discretionary refund must be approved by an authorized administrator, recorded in our billing records, reconciled with the payment provider and coordinated with an invoice correction or credit note. Mandatory customer rights under applicable law are unaffected.</p>
      <h2>Duplicate or erroneous payments</h2>
      <p>A verified duplicate or technical overpayment is reconciled against the original immutable payment orders. Coresome never double-credits a wallet and does not repeat a provider refund when an earlier request has an uncertain outcome.</p>
      <h2>Chargebacks and disputes</h2>
      <p>A bank or Revolut dispute may freeze the corresponding credits and prevent further deployments. A confirmed chargeback creates a ledger debit for the proportional purchased credits even when that produces a negative balance; any affected running compute is stopped. Encrypted storage is retained according to the storage policy.</p>
      <h2>Provider timing</h2>
      <p>Revolut refunds can take up to two days or longer to reach a final state. Coresome reconciles refund state server-side and records every change. Customers should not open a second payment or repeat checkout while a refund is pending.</p>
      <h2>Activation condition</h2>
      <p>A refund is initiated only for an eligible customer request, verified duplicate or approved correction. Every refund is reconciled with Revolut and, where applicable, the related SmartBill invoice or credit note.</p>
    </LegalShell>
  );
}

export function StorageRetentionPolicyPage() {
  return (
    <LegalShell eyebrow="Data lifecycle" title="Storage Retention and Deletion Policy" description="How encrypted local workspaces are retained during Stop, unpaid balances and permanent termination.">
      <h2>Normal Stop</h2>
      <p>Stop shuts down the workload, releases GPU, CPU, RAM and compute ports, and keeps the encrypted local workspace on its original rig. The entire reserved SSD allocation is billed at the storage-only rate. Browser files and downloads remain available without reserving a GPU.</p>
      <h2>Permanent termination</h2>
      <p>Termination requires explicit acknowledgement of data loss. Coresome stops the selected container, closes active metering, removes only that instance&apos;s storage and destroys its encrypted-volume key. Unrelated containers, mining units and other customers are preserved.</p>
      <h2>Unpaid storage</h2>
      <p>The configured storage policy uses a seven-day grace window and a warning three days before any eventual retention action. A zero GPU balance stops compute but does not itself destroy files. Automatic deletion for non-payment is not currently activated; no deletion may rely only on an inaccessible notice or an unreviewed recovery window.</p>
      <h2>Backups and legal holds</h2>
      <p>Encrypted backups protect platform databases and configuration, not customer workspace contents. A legal hold, security investigation or accounting obligation may require specified platform records to be preserved. Platform backup retention and deletion follow operating policy and applicable legal obligations.</p>
      <h2>Customer action</h2>
      <p>Customers should download required files before termination. Reversing termination is not guaranteed. The owning account can verify the unique SSH host-key fingerprint for a deployment before connecting.</p>
    </LegalShell>
  );
}

export function SecuritySharedResponsibilityPage() {
  return (
    <LegalShell eyebrow="Security boundary" title="Security and Shared Responsibility" description="Measured Coresome controls, customer responsibilities and the residual shared-kernel and GPU trust boundary.">
      <h2>Coresome responsibilities</h2>
      <p>Coresome maintains exact NVIDIA GPU UUID assignment through native CDI, read-only container roots, minimum Linux capabilities, Docker seccomp and AppArmor profiles, no-new-privileges, bounded CPU/RAM/PIDs/tmpfs, private encrypted workspace storage, network denial of host and peer services, signed catalog controls, audit logs and role-protected administration.</p>
      <h2>Customer responsibilities</h2>
      <p>Customers must protect their SSH private keys and application credentials, patch and configure software they install, secure any private service they run, respect model and software licences, and report suspected cross-account access or host compromise promptly.</p>
      <h2>Shared-kernel and NVIDIA trust boundary</h2>
      <p>Native Docker containers share the Linux host kernel and NVIDIA driver trusted computing base. Container hardening does not turn them into virtual machines and does not eliminate kernel or driver vulnerabilities. Customer workloads are available to approved accounts under this documented shared boundary. Workloads that require hardware-verified GPU erasure or a virtual-machine security boundary are not offered.</p>
      <h2>GPU sanitization limitation</h2>
      <p>All current GPUs remain classified according to the documented sanitization matrix. A healthy <code>nvidia-smi</code> result, successful CUDA allocation or failed marker recovery scan is not proof of hardware sanitization. Sanitization-sensitive workloads remain prohibited until supported reset or erase procedures are validated on isolated hardware and recorded per physical GPU.</p>
      <h2>No certification claim</h2>
      <p>Coresome distinguishes functional testing, security regression checks, vulnerability scanning and independent assurance. Automated checks and browser acceptance do not constitute SOC 2, ISO 27001 or another independent certification.</p>
    </LegalShell>
  );
}

export function LegalCompanyPage() {
  return (
    <LegalShell eyebrow="Corporate identity" title="Legal company information" description="Verified operating company data used for Coresome invoices, payments and contractual notices.">
      <h2>Operating company</h2>
      <dl className="legal-facts">
        <div><dt>Legal name</dt><dd>{COMPANY.name}</dd></div>
        <div><dt>Tax identification number</dt><dd>{COMPANY.taxId}</dd></div>
        <div><dt>Trade Registry number</dt><dd>{COMPANY.registry}</dd></div>
        <div><dt>Registered address</dt><dd>{COMPANY.address}</dd></div>
        <div><dt>VAT status</dt><dd>{COMPANY.vat}</dd></div>
      </dl>
      <h2>Separate companies and accounts</h2>
      <p>ZECE LA INFORMATICA S.R.L. and the educational services operated under zecelainfo.ro or zecelaexamene.ro are separate business activities. Their payment credentials, invoicing configuration, customer records and invoice series are outside Coresome&apos;s operating identity. Coresome uses a dedicated invoice series and dedicated credentials wherever the provider supports them.</p>
      <h2>Verification evidence</h2>
      <p>The legal name, tax identifier, registration number, address and VAT status were cross-checked against the official Romanian ANAF public taxpayer service on 20 December 2026 and against the existing SmartBill account mapping. The owner confirmed on 24 December 2026 that the company is not registered for standard Romanian VAT and authorized commercial payment activation. Formal company documents and provider credentials remain outside Git.</p>
      <h2>Public contact</h2>
      <p>The official public domain is <code>coresome.eu</code>. Coresome uses <code>support@coresome.eu</code>, <code>billing@coresome.eu</code>, <code>contact@coresome.eu</code>, <code>noreply@coresome.eu</code> and <code>alerts@coresome.eu</code> for the corresponding support, billing, contact, transactional and operational communications.</p>
    </LegalShell>
  );
}
