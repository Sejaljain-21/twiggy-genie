"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ASSISTANTS } from "@/lib/assistants";
import { call, useRequest } from "@/lib/request";
import type { NewConnection } from "@/lib/types";
import { useKeptFocus } from "@/lib/use-kept-focus";
import { CopyButton, ErrorNote } from "./controls";

// Pick an assistant, make a token for it, copy the finished config.
export function TokenGuide({ url }: { url: string }) {
  const router = useRouter();
  const { busy, error, run } = useRequest();
  const keptFocus = useKeptFocus<HTMLDivElement>();
  const [assistant, setAssistant] = useState(ASSISTANTS[0]);
  const [token, setToken] = useState<string | null>(null);

  function createToken() {
    run(async () => {
      const made = await call<NewConnection>("POST", "/api/connections", {
        label: assistant.name,
      });
      setToken(made.token);
      router.refresh();
    });
  }

  const config = assistant.config(url, token ?? "your-token");
  return (
    <div className="grid gap-4">
      <fieldset>
        <legend className="mb-2">Which assistant do you use?</legend>
        <div className="flex flex-wrap gap-2">
          {ASSISTANTS.map((option) => (
            <label key={option.name} className="chip">
              <input
                type="radio"
                name="assistant"
                className="sr-only"
                checked={option === assistant}
                onChange={() => {
                  setAssistant(option);
                  setToken(null);
                }}
              />
              {option.name}
            </label>
          ))}
        </div>
      </fieldset>
      <p>{assistant.how}</p>
      <pre className="field font-stretch-condensed text-sm whitespace-pre-wrap">
        {config}
      </pre>
      <div {...keptFocus} className="flex flex-wrap items-center gap-4">
        {token ? (
          <CopyButton text={config} />
        ) : (
          <button
            type="button"
            className="btn btn-main"
            aria-disabled={busy}
            onClick={createToken}
          >
            {busy ? "Creating a token" : `Create a token for ${assistant.name}`}
          </button>
        )}
        <output className="min-w-0 flex-1 basis-64">
          {token &&
            `The token is filled in and is only shown this once. With it, ${assistant.name} can order as you, so keep it to yourself.`}
        </output>
      </div>
      <ErrorNote>{error}</ErrorNote>
    </div>
  );
}
