// Only product categories can seed a request. Never carry the current query or fragment.
const interests = new Map([
  ["/gpu-cloud", "development"], ["/gpus", "development"],
  ["/apps/development", "development"], ["/apps/llm", "inference"],
  ["/apps/training", "training"], ["/apps/image", "image"], ["/apps/video", "video"],
]);

export function accessPath(pathname: string) {
  const product = pathname.startsWith("/apps/") ? pathname.split("/", 3).join("/") : pathname;
  const purpose = interests.get(product);
  return purpose ? "/early-access?use=" + purpose : "/early-access";
}
