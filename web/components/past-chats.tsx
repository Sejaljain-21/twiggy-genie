"use client";

import { useEffect, useRef, useState } from "react";
import { clock, day } from "@/lib/format";
import { call } from "@/lib/request";
import type { PastChat } from "@/lib/types";
import { ErrorNote } from "./controls";
import { Icon } from "./icons";

// Render it to open it. The list is read each time, so it is never old.
export function PastChats({
  openId,
  onPick,
  onClose,
}: {
  openId: string;
  onPick: (chatId: string) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [chats, setChats] = useState<PastChat[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    dialog.current?.showModal();
    call<{ chats: PastChat[] }>("GET", "/api/chat/history")
      .then((found) => setChats(found.chats))
      .catch((problem: Error) => setError(problem.message));
  }, []);

  function pick(chatId: string) {
    dialog.current?.close();
    if (chatId !== openId) onPick(chatId);
  }

  return (
    <dialog
      ref={dialog}
      className="dialog"
      aria-labelledby="past-chats-title"
      onClose={onClose}
    >
      <div className="flex items-center justify-between">
        <h2 id="past-chats-title" className="text-xl font-bold">
          Past chats
        </h2>
        <button
          type="button"
          aria-label="Close"
          className="-mr-3 grid size-11 place-items-center"
          onClick={() => dialog.current?.close()}
        >
          <Icon name="close" />
        </button>
      </div>
      <div className="mt-2 min-h-24">
        <ErrorNote>{error}</ErrorNote>
        {!chats && !error && <p className="text-soft">Loading</p>}
        {chats?.length === 0 && (
          <p className="text-soft">
            Nothing yet. A chat is listed here after your first message.
          </p>
        )}
        <ul className="-mx-2 max-h-[60dvh] overflow-y-auto [scrollbar-width:thin]">
          {chats?.map(({ chat_id, title, said_at }) => (
            <li key={chat_id}>
              <button
                type="button"
                aria-current={chat_id === openId || undefined}
                className="flex min-h-14 w-full items-center gap-3 rounded-lg px-2 text-left hover:bg-steel aria-[current=true]:bg-steel"
                onClick={() => pick(chat_id)}
              >
                <span className="min-w-0 flex-1 truncate font-medium">
                  {title}
                </span>
                <span className="shrink-0 text-sm text-soft">
                  {chat_id === openId
                    ? "Open now"
                    : `${day(said_at)}, ${clock(said_at)}`}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </dialog>
  );
}
