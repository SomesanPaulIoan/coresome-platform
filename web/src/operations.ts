// Only display names and timing enter this store. Never retain URLs, bodies or credentials.
type Phase = "running" | "complete" | "failed" | "cancelled";
export type Operation = { id: number; since: number; label: string; phase: Phase };
let serial = 0;
let snapshot: Operation[] = [];
const listeners = new Set<() => void>();
export const operations = {
  read: () => snapshot,
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => { listeners.delete(listener); };
  }
};
export function track(label: string) {
  const operation: Operation = { id: ++serial, since: Date.now(), label, phase: "running" };
  const publish = (phase?: Phase) => {
    snapshot = snapshot.filter(item => item.id !== operation.id);
    if (phase) snapshot.push({ ...operation, phase });
    listeners.forEach(listener => listener());
  };
  // Fast requests already have local button feedback. Avoid flashing a second notice.
  const timer = window.setTimeout(() => publish("running"), 450);
  return (phase: Phase) => {
    window.clearTimeout(timer);
    if (!snapshot.some(item => item.id === operation.id)) return;
    publish(phase);
    window.setTimeout(() => publish(), 3500);
  };
}
export function activityLabel(path: string, method: string) {
  if (path.includes("/admin/")) {
    if (path.includes("invitation")) return "Updating invitations";
    if (path.includes("invoice")) return "Processing invoice request";
    if (path.includes("cache")) return "Updating model cache";
    if (path.includes("support")) return "Updating support request";
    if (path.includes("notification")) return "Updating notifications";
    return method === "GET" ? "Loading operations" : "Applying administrative change";
  }
  if (path.includes("/instance-names")) return "Reserving a name";
  if (path.endsWith("/instances")) return "Submitting deployment";
  if (path.includes("/instances/")) return "Updating instance";
  if (path.includes("/billing/")) return "Processing billing request";
  if (path.includes("/auth/")) return "Checking account access";
  if (path.includes("/support")) return "Updating support request";
  return "Saving changes";
}
