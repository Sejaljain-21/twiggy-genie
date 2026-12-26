import "server-only";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import type { User } from "./types";

const API_URL = process.env.API_URL ?? "http://127.0.0.1:8010";

// Reads from the API while the page renders, as the visitor: their cookie is
// passed along. Null means they are not signed in, or the thing is not there.
export async function find<T>(path: string): Promise<T | null> {
  const cookie = (await headers()).get("cookie") ?? "";
  const response = await fetch(API_URL + path, { headers: { cookie } });
  if (response.status === 401 || response.status === 404) return null;
  if (!response.ok) throw new Error(`${path} answered ${response.status}`);
  return response.json();
}

// The same, for things that must be there. Anything else shows the error page.
export async function get<T>(path: string): Promise<T> {
  const found = await find<T>(path);
  if (found === null) throw new Error(`${path} was not found`);
  return found;
}

// Sends signed-out visitors to log in, and back to `here` afterwards.
export async function requireUser(here: string): Promise<User> {
  const user = await find<User>("/api/me");
  return user ?? redirect(`/login?next=${encodeURIComponent(here)}`);
}
