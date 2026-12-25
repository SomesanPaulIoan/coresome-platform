# Browser Workspace

The browser workspace gives an approved customer access to an existing GPU instance without installing an SSH client. It does not create or replace a reservation.

## Available tools

The instance page exposes tools according to the accepted template and authoritative deployment state:

- **Web Terminal:** real PTY inside the READY container.
- **File Manager:** quota-aware file browsing and transfers under `/workspace`.
- **JupyterLab:** notebook service through its isolated browser origin.
- **Guided application:** reviewed ComfyUI, Ollama, transcription, fine-tuning or inference workflow.

Actions are rendered from the deployment capability snapshot, and the backend rechecks ownership, state and template support. Opening a tool never creates a GPU allocation, storage claim, support record or price.

## Terminal

Wait for READY, select **Web Terminal**, and confirm the prompt starts in `/workspace`. The shell runs inside the same container as the workload, not on the physical host.

Multiple terminal tabs share the same container and workspace. Closing a tab closes only that connection. Closing all tabs does not stop or rebill the instance. Output and input are not recorded for analytics.

## File Manager

File Manager is rooted at encrypted `/workspace` and cannot browse the host or container system paths. Use it to:

- upload files in resumable chunks;
- download or stream multiple files as ZIP;
- rename or remove selected paths;
- inspect consumed and available quota.

The File Manager rejects traversal, symlink escapes and reserved transfer paths. Transfer cancellation closes the associated process and removes partial transfer metadata without making the data exceed the filesystem quota.

## JupyterLab

Select **Open JupyterLab** from the READY instance rather than constructing a URL. Jupyter runs on container loopback and is reached through a separate authenticated public origin.

The dashboard and notebook origin do not share browser cookies. The per-instance Jupyter secret remains inside the container and is not placed in browser JavaScript or a copyable URL. Notebook files and exported data belong under `/workspace`.

## Guided applications

Guided workspaces expose reviewed models, parameters and bounded operations through fixed server adapters. They are not generic proxies.

- ComfyUI permits reviewed image and video workflows with third-party nodes disabled.
- Ollama uses reviewed cached models and a bounded interface.
- Media, inference and fine-tuning guides expose exact configured templates.
- The browser cannot provide an upstream hostname, container ID, port or shell command.

## Session lifecycle

Browser connections use one-time connect codes in URL fragments and deployment/tool-scoped cookies. Closing or reconnecting a tab does not stop the instance or rebill it.

Access is revoked on:

- logout or sign-out;
- account suspension;
- Stop, Restart or Terminate;
- loss of READY state;
- session expiry;
- service failure or authorization uncertainty.

Reconnect by reopening the tool from the instance page. Opening File Manager for a supported stopped instance preserves storage and does not resume compute.

## Accessibility and appearance

The workspace supports keyboard navigation, responsive panes, reduced motion and light/dark appearance. Terminal focus is contained while the terminal has input; navigation and polling do not force focus away from another control.

For protocol and isolation details, see [Browser Access Gateway](ACCESS_GATEWAY.md). For file limits, see [File Manager](FILE_MANAGER.md).
