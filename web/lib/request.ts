"use client";

import { useRef, useState, useTransition } from "react";

// These work without an account, so a 401 from them does not mean that a
// session ended.
const PUBLIC = /^\/api\/(auth|group)\//;

// Sends JSON and returns the response. Failures carry the server's own words.
export async function request(
  method: string,
  path: string,
  body?: unknown,
): Promise<Response> {
  const response = await fetch(path, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }).catch(() => {
    throw new Error("Could not reach Twiggy. Check your internet.");
  });
  if (response.ok) return response;

  // Every signed-in page sends people to log in and brings them back.
  if (response.status === 401 && !PUBLIC.test(path)) location.reload();

  const problem = await response.json().catch(() => null);
  throw new Error(
    problem?.message ?? "Something broke on our side. Please try again.",
    { cause: response.status },
  );
}

export async function call<T = void>(
  method: string,
  path: string,
  body?: unknown,
): Promise<T> {
  const response = await request(method, path, body);
  return response.status === 204 ? (undefined as T) : response.json();
}

// Runs one piece of work for a button or a form. `busy` stays true until the
// work is done, including any page change it starts. A second press is ignored
// until then, so the button needs only aria-disabled. A disabled button would
// lose the keyboard focus.
export function useRequest() {
  const [busy, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);

  function run(work: () => Promise<void>) {
    if (busy) return;
    // Taken away first, so that the same error is read out again.
    setError(null);
    startTransition(async () => {
      try {
        await work();
      } catch (problem) {
        setError((problem as Error).message);
      }
    });
  }

  return { busy, error, run };
}

// For plus and minus buttons, where every press counts: a press during the work
// waits for its turn.
export function useQueue() {
  const [error, setError] = useState<string | null>(null);
  const last = useRef(Promise.resolve());

  function add(work: () => Promise<void>) {
    setError(null);
    last.current = last.current
      .then(work)
      .catch((problem: Error) => setError(problem.message));
  }

  return { error, add };
}
