# Shared responsibility and data handling

Coresome provides the physical GPU infrastructure, scheduler, container runtime, encrypted storage and account controls. You control the code, data, model choices, credentials and workload configuration inside the instance. Clear ownership makes it easier to operate safely and reason about incidents.

## Coresome responsibilities

Coresome is responsible for:

- maintaining the offered GPU hosts and qualified runtime images;
- allocating exact GPU devices and preserving same-host lifecycle safety;
- keeping the container profile, private management services and account APIs separated from customer code;
- enforcing GPU, CPU, memory, storage and network limits;
- protecting browser sessions, SSH ingress, payment secrets and billing records;
- recording verified payment and lifecycle events without duplicate ledger effects;
- preserving the published legal terms and customer-support contact paths.

Coresome does not automatically review customer code, prompts, model outputs or third-party datasets. A qualified runtime image means the tested stack and configuration passed qualification; it is not a claim that every package installed later is secure or compatible.

## Customer responsibilities

You are responsible for:

- protecting your Coresome password, session, personal SSH keys and workload tokens;
- verifying SSH host keys and revoking compromised keys;
- choosing the right qualified template, GPU count, memory, context length and storage for the workload;
- reviewing the license, acceptable-use policy and redistribution terms of every model, dataset and package;
- not placing private keys, long-lived credentials or unnecessary personal data in source control, notebooks, prompts or shared files;
- backing up data you need before Stop, host changes or Terminate;
- patching customer-installed packages and configuring authentication if you expose a process inside the instance;
- stopping or terminating resources you no longer need and monitoring wallet and usage notices.

Use least privilege inside the workspace. If a script only needs one model API key, do not pass it the entire account environment. Delete temporary credentials and datasets when the job ends. An instance is a compute environment, not a secrets vault or a guaranteed backup service.

## Data lifecycle

Workspace files are stored on encrypted local storage attached to the instance's host. They persist across Stop/Start and Restart. Terminating the instance destroys the encrypted workspace and its key unless a documented legal hold requires preservation; Coresome does not provide a customer-recovery copy after ordinary termination. Platform database backups do not contain customer workspaces.

Uploads and downloads are scoped to the authenticated account and deployment. File Manager, SFTP, SCP and browser downloads may appear in browser history, terminal history or the customer's own tooling according to the customer's configuration. Coresome does not record terminal input/output or customer file contents for analytics. Operational metadata such as lifecycle events, usage intervals and connection authorization events can be retained for security, billing and audit purposes as described in the [privacy policy](/legal/en/privacy).

Model files can be loaded from a reviewed host cache. That cache holds only public, explicitly redistributable artifacts with pinned revisions, and it is separate from customer-private data. Do not assume a private model uploaded to your workspace becomes part of the shared cache.

Automatic deletion for non-payment is not currently activated. A low balance can stop running compute while the encrypted workspace remains subject to the published retention and storage-only policy. Always download important files and terminate an instance when you no longer need them.

## Incidents and communication

If you suspect unauthorized access, revoke the affected SSH key or session, stop affected workloads when safe and contact `support@coresome.eu`. Do not delete evidence you may need to understand the event unless the data itself is harmful to retain. Coresome evaluates incidents against the affected services and may revoke grants or isolate resources. Any communication should avoid sending live credentials.

Internal functional tests, vulnerability scans and security regression tests are separate evidence categories. None is represented as an independent audit or certification. The [security model](/docs/security-model) explains the shared-kernel and driver boundary in detail.

The [privacy policy](/legal/en/privacy), [acceptable-use policy](/legal/en/acceptable-use), [storage retention policy](/legal/en/storage-retention-deletion-policy) and [security shared responsibility policy](/legal/en/shared-responsibility-security-policy) remain the governing legal documents. Technical documentation explains how the current system behaves and does not replace those terms.
