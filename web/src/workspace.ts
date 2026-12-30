import { api, ApiError } from "./api";

export type WorkspaceTool = "terminal" | "files" | "jupyter" | "application";

export async function openWorkspaceWindow(
  deploymentId: string,
  tool: WorkspaceTool,
  stillAvailable: () => boolean,
  title?: string,
): Promise<void> {
  const popup = window.open("", "_blank");
  if (!popup) {
    throw new Error(
      "Allow pop-ups for Coresome so the browser workspace can open in a protected tab.",
    );
  }
  popup.opener = null;
  popup.document.title = title || "Opening Coresome workspace";
  popup.document.body.textContent =
    "Authorizing your browser workspace session…";
  try {
    const grant = await api<{ connect_url: string }>(
      `/api/v1/instances/${encodeURIComponent(deploymentId)}/workspace/grants`,
      { method: "POST", body: { tool } },
    );
    if (!stillAvailable()) { popup.close(); return; }
    popup.location.replace(grant.connect_url);
  } catch (caught) {
    popup.close();
    throw caught instanceof ApiError
      ? caught
      : new Error("The browser workspace could not be opened.");
  }
}
