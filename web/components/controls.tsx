"use client";

import { type ReactNode, useEffect, useRef, useState } from "react";
import { useRequest } from "@/lib/request";

export function ErrorNote({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <p role="alert" className="font-medium text-chilli">
      {children}
    </p>
  );
}

export function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <button type="button" className="btn btn-plain min-w-24" onClick={copy}>
      <span aria-live="polite">{copied ? "Copied" : "Copy"}</span>
    </button>
  );
}

// One line to copy. It is a field, so it can also be selected by hand.
export function CopyField({ label, text }: { label: string; text: string }) {
  return (
    <div className="flex gap-2">
      <input
        readOnly
        aria-label={label}
        className="field min-w-0"
        value={text}
        onFocus={(event) => event.target.select()}
      />
      <CopyButton text={text} />
    </div>
  );
}

// A question that must be answered before anything happens. Render it to open
// it. Escape means no, and the no button comes first because the first button is
// the one that Enter presses.
export function AskDialog({
  title,
  children,
  yes,
  busy,
  onYes,
  onNo,
}: {
  title: string;
  children: ReactNode;
  yes: string;
  busy: boolean;
  onYes: () => void;
  onNo: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => dialog.current?.showModal(), []);

  return (
    <dialog
      ref={dialog}
      className="dialog"
      aria-labelledby="ask-title"
      onClose={onNo}
    >
      <h2 id="ask-title" className="text-xl font-bold">
        {title}
      </h2>
      <div className="mt-2 text-soft">{children}</div>
      <div className="mt-5 flex flex-wrap gap-2">
        {/* Closing it gives the keyboard focus back to where it was. */}
        <button
          type="button"
          className="btn btn-plain"
          onClick={() => dialog.current?.close()}
        >
          No, keep it
        </button>
        <button
          type="button"
          className="btn btn-ink"
          aria-disabled={busy}
          onClick={onYes}
        >
          {yes}
        </button>
      </div>
    </dialog>
  );
}

// A button that asks first. `about` is for people who hear the button without
// seeing what it belongs to.
export function AskButton({
  label,
  about,
  title,
  detail,
  yes,
  onYes,
}: {
  label: string;
  about?: string;
  title: string;
  detail: string;
  yes: string;
  onYes: () => Promise<void>;
}) {
  const [asking, setAsking] = useState(false);
  const { busy, error, run } = useRequest();

  return (
    <>
      <button
        type="button"
        aria-label={about && `${label} ${about}`}
        className="link"
        onClick={() => setAsking(true)}
      >
        {label}
      </button>
      {asking && (
        <AskDialog
          title={title}
          yes={yes}
          busy={busy}
          onYes={() =>
            run(async () => {
              await onYes();
              setAsking(false);
            })
          }
          onNo={() => setAsking(false)}
        >
          <p>{detail}</p>
          <ErrorNote>{error}</ErrorNote>
        </AskDialog>
      )}
    </>
  );
}
