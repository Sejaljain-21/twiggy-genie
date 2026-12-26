"use client";

import { useState } from "react";
import { call, useRequest } from "@/lib/request";
import { useKeptFocus } from "@/lib/use-kept-focus";
import { ErrorNote } from "./controls";

export function ConsentButtons({ id, client }: { id: string; client: string }) {
  const { busy, error, run } = useRequest();
  const [answered, setAnswered] = useState(false);
  const keptFocus = useKeptFocus<HTMLDivElement>();

  function answer(allow: boolean) {
    run(async () => {
      const { redirect_to } = await call<{ redirect_to: string }>(
        "POST",
        `/api/oauth/requests/${id}`,
        { allow },
      );
      // The assistant chose this address. The API takes no scripts there.
      location.assign(redirect_to);
      // An app on this computer opens beside this page, which stays.
      setAnswered(true);
    });
  }

  return (
    <div {...keptFocus} className="grid gap-3">
      {answered ? (
        <p className="font-medium">Done. Go back to {client}.</p>
      ) : (
        <div className="flex gap-3">
          <button
            type="button"
            className="btn btn-main flex-1"
            aria-disabled={busy}
            onClick={() => answer(true)}
          >
            Allow
          </button>
          <button
            type="button"
            className="btn btn-plain flex-1"
            aria-disabled={busy}
            onClick={() => answer(false)}
          >
            Deny
          </button>
        </div>
      )}
      <ErrorNote>{error}</ErrorNote>
    </div>
  );
}
