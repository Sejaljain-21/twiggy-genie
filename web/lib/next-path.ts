// Where to go after logging in. Only a path on this site is accepted, so a
// crafted link cannot send people elsewhere. Browsers read "//" and "/\" as
// the start of another address and skip tabs and new lines, so all are refused.
export function nextPath(next: unknown): string {
  const isLocal =
    typeof next === "string" && /^\/(?![/\\])[^\s\\]*$/.test(next);
  return isLocal ? next : "/chat";
}
