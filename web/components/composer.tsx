"use client";

import { type KeyboardEvent, type RefObject, useState } from "react";
import type { Language, useVoice } from "@/lib/use-voice";
import { Icon } from "./icons";

export function Composer({
  box,
  busy,
  voice,
  onSay,
  onNew,
  onHistory,
}: {
  box: RefObject<HTMLTextAreaElement | null>;
  busy: boolean;
  voice: ReturnType<typeof useVoice>;
  onSay: (text: string) => Promise<boolean>;
  onNew: (() => void) | null;
  onHistory: () => void;
}) {
  const [draft, setDraft] = useState("");
  const [language, setLanguage] = useState<Language>("en-IN");
  const isListening = voice.transcript !== null;
  // What is said goes behind what was typed before.
  const withSpoken = (spoken: string) => `${draft} ${spoken}`.trim();

  async function send(text: string) {
    setDraft("");
    const answered = await onSay(text);
    // Nobody should have to type it again because the network failed.
    if (!answered) setDraft((typed) => typed || text);
  }

  function submit() {
    if (draft.trim() && !busy) send(draft.trim());
  }

  function onKeyDown(event: KeyboardEvent) {
    // While a Hindi keyboard is composing a word, Enter only picks the word.
    if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
    if (event.shiftKey) return;
    event.preventDefault();
    submit();
  }

  return (
    <form
      className="mx-auto w-full max-w-2xl px-4 pb-[max(0.5rem,env(safe-area-inset-bottom))]"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <div className="flex items-end gap-1 rounded-xl bg-steel p-1 shadow-[inset_0_0_0_1px_var(--edge)] focus-within:shadow-[inset_0_0_0_2px_var(--ink)]">
        <textarea
          ref={box}
          aria-label="Message Genie"
          rows={1}
          maxLength={1000}
          enterKeyHint="send"
          placeholder={isListening ? "Listening" : "Say what you feel like"}
          className="field-sizing-content max-h-40 min-h-11 min-w-0 flex-1 resize-none bg-transparent px-3 py-2.5 placeholder:text-soft focus-visible:outline-none"
          readOnly={isListening}
          value={
            voice.transcript === null ? draft : withSpoken(voice.transcript)
          }
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onKeyDown}
        />
        {voice.canListen && (
          <button
            type="button"
            aria-label={isListening ? "Send what I said" : "Speak"}
            aria-pressed={isListening}
            disabled={busy}
            className={`btn px-3 ${isListening ? "btn-ink animate-pulse" : ""}`}
            onClick={() =>
              isListening
                ? voice.finish()
                : voice.listen(language, (heard) => send(withSpoken(heard)))
            }
          >
            <Icon name={isListening ? "stop" : "mic"} />
          </button>
        )}
        <button
          type="submit"
          aria-label={busy ? "Wait for Genie to finish" : "Send"}
          disabled={busy || isListening || !draft.trim()}
          className="btn btn-ink px-3"
        >
          <Icon name="send" />
        </button>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 text-sm text-soft">
        {voice.canSpeak && (
          <button
            type="button"
            aria-pressed={voice.readsAloud}
            className="flex min-h-11 items-center gap-1.5 aria-pressed:text-ink"
            onClick={voice.toggleReadsAloud}
          >
            <Icon name={voice.readsAloud ? "sound" : "silent"} />
            {voice.readsAloud ? "Reading aloud" : "Read aloud"}
          </button>
        )}
        {voice.canListen && (
          <label className="flex items-center gap-1">
            Speak in
            <select
              className="min-h-11 bg-transparent"
              value={language}
              onChange={(event) => setLanguage(event.target.value as Language)}
            >
              <option value="en-IN">English</option>
              <option value="hi-IN">हिन्दी</option>
            </select>
          </label>
        )}
        <div className="ml-auto flex gap-4">
          <button
            type="button"
            className="min-h-11"
            disabled={busy}
            onClick={onHistory}
          >
            Past chats
          </button>
          {onNew && (
            <button
              type="button"
              className="min-h-11"
              disabled={busy}
              onClick={onNew}
            >
              New chat
            </button>
          )}
        </div>
      </div>
    </form>
  );
}
