# Browser workspace

The Coresome browser workspace is a deployment-scoped way to work without installing an SSH client. It uses short-lived authorization and separate connection paths for the terminal, file manager and qualified applications.

## Tools in an instance

The exact tools displayed depend on the template and current state:

- **Web Terminal:** a real interactive PTY inside the READY container.
- **File Manager:** quota-aware browsing, uploads, downloads and ZIP operations under `/workspace`.
- **JupyterLab:** an isolated notebook service in approved templates.
- **Application workspace:** Open the application from its instance when it is ready. Launch controls are disabled during transitions. After Stop, eligible workspaces retain File Manager access. Terminate permanently deletes the workspace.

Opening a browser tool does not create a new GPU reservation, add storage or duplicate the hourly price. Each tool connects to the existing READY deployment.

## Open a Web Terminal

1. Open the instance page after its state is **READY**.
2. Select **Web Terminal**.
3. Wait for the terminal to connect and show a prompt.
4. Start inside `/workspace` with `pwd` and `ls -la`.

The terminal runs in the same container as the workload. Commands execute as the container's configured customer user within the instance's capabilities and filesystem limits. It is not a shell on the physical host.

You can open multiple terminal tabs. Tabs share the same running container and workspace; they do not reserve additional resources. Closing a tab closes only that terminal session. Closing every tab does not stop the instance or end billing.

Terminal sessions are interactive. Avoid placing secrets directly on a command line where they appear in process lists or shell history. For long jobs, write output to files under `/workspace` and use a supervised process or notebook so work survives a browser reconnection.

## Use qualified applications

From **Apps**, deploy a qualified application configuration, wait for READY and select its application button. Supported examples include:

- **Ollama** for the reviewed small language model;
- **Coresome Image Studio** for multi-model image workflows. Choose **Open Image Studio**.
- **Coresome Creator Studio** for video projects. Choose **Open Creator Studio**.
- **ComfyUI** for standalone workflows. Choose **Open ComfyUI**.
- **JupyterLab** for notebooks and Python notebooks;
- **Audio Transcription** for the qualified Whisper workflow.

The guided application page controls the model, parameters and allowed workflow. A custom model or node that is not part of the reviewed configuration is not automatically supported. Use the template's terminal only when you are prepared to manage the dependency and license yourself within the workspace quota.

## JupyterLab access

JupyterLab runs inside the workload container on loopback with authentication enforced by the platform. Coresome's browser gateway authenticates your account, checks deployment ownership and state, and forwards only the approved notebook path for that deployment. The Jupyter service is not a public listener and does not accept an arbitrary destination from the browser.

Jupyter uses an isolated browser context from the main Coresome dashboard. Use the instance's approved **Open JupyterLab** action rather than copying a notebook URL into a different tab or origin. A token is not intended to be exposed in a shareable URL.

Notebook files you want to retain belong under `/workspace`; export or download them before termination. Dependencies installed into the read-only image do not persist unless placed in the workspace environment or a project-specific virtual environment.

## Session and lifecycle behavior

Browser access uses one-time connection grants and deployment-scoped cookies. Access is revoked when the deployment leaves READY, when an instance is stopped or terminated, when your account is suspended or when a session expires. Reconnect by opening the tool again from the instance page.

Stop closes compute sessions. When supported, File Manager remains available in a GPU-less state so you can retrieve files. Start brings compute back after compatible GPUs are reacquired. Terminate revokes all access and removes the workspace.

## Keyboard and accessibility

The workspace is designed for keyboard navigation, responsive panes and light or dark appearance. Use the browser's zoom controls if terminal text is too small. A terminal captures keyboard input while focused, so use the documented focus shortcut or click outside the terminal before navigating the page.

If the terminal disconnects, check the instance state before reconnecting. A host-side interruption is different from a closed browser tab. See [File Manager and transfers](/docs/file-manager) or [SSH tools on Linux, macOS and Windows](/docs/desktop-ssh-tools) for alternate file access.
