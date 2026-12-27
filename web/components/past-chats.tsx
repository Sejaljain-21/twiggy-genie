"use client";

import { type ReactNode, type RefObject, useEffect, useState } from "react";
import { clock, day } from "@/lib/format";
import { call } from "@/lib/request";
import type { Chat, PastChat } from "@/lib/types";
import { ErrorNote } from "./controls";
import { Icon } from "./icons";

// The list is read again after every answer, because that moves a chat to the
// top, and the first message of a new one puts it on the list.
export function usePastChats(initial: PastChat[], { chat_id, messages }: Chat) {
  const [chats, setChats] = useState(initial);
  const [error, setError] = useState<string | null>(null);
  const lastId = messages.at(-1)?.id;

  // biome-ignore lint/correctness/useExhaustiveDependencies: another chat can be as long as this one
  useEffect(() => {
    if (lastId === 0) return; // still being written
    let isOld = false;
    call<{ chats: PastChat[] }>("GET", "/api/chat/history").then(
      (found) => {
        if (isOld) return;
        setChats(found.chats);
        setError(null);
      },
      (problem: Error) => !isOld && setError(problem.message),
    );
    return () => {
      isOld = true;
    };
  }, [chat_id, lastId]);

  return { chats, error };
}

// Beside the chat on a wide screen, and in a drawer on a small one.
export function PastChats({
  chats,
  error,
  openId,
  busy,
  onPick,
  onNew,
}: {
  chats: PastChat[];
  error: string | null;
  openId: string;
  busy: boolean;
  onPick: (chatId: string) => void;
  onNew: (() => void) | null;
}) {
  return (
    <>
      <button
        type="button"
        className="btn btn-plain mx-3 mt-3 justify-start px-3"
        disabled={busy || !onNew}
        onClick={() => onNew?.()}
      >
        <Icon name="plus" />
        New chat
      </button>
      <h2 className="mx-3 mt-4 flex items-center gap-2 px-3 pb-1 text-sm font-semibold text-soft">
        <Icon name="history" />
        Past chats
      </h2>
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 pb-3 [scrollbar-width:thin]">
        <ErrorNote>{error}</ErrorNote>
        {chats.length === 0 && !error && (
          <p className="px-3 py-2 text-sm text-soft">
            Nothing yet. A chat is listed here after your first message.
          </p>
        )}
        <ul className="grid gap-0.5">
          {chats.map(({ chat_id, title, said_at }) => (
            <li key={chat_id}>
              <button
                type="button"
                aria-current={chat_id === openId || undefined}
                disabled={busy}
                className="w-full rounded-lg px-3 py-2 text-left leading-snug hover:bg-steel aria-[current=true]:bg-steel"
                onClick={() => onPick(chat_id)}
              >
                <span className="block truncate font-medium">{title}</span>
                <span className="text-sm text-soft">
                  {day(said_at)}, {clock(said_at)}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}

export function PastChatsDrawer({
  drawer,
  children,
}: {
  drawer: RefObject<HTMLDialogElement | null>;
  children: ReactNode;
}) {
  return (
    <dialog
      ref={drawer}
      className="drawer"
      closedby="any"
      aria-label="Your chats"
    >
      <div className="flex h-dvh flex-col pt-[env(safe-area-inset-top)]">
        <button
          type="button"
          aria-label="Close"
          className="grid size-12 shrink-0 place-items-center self-end"
          onClick={() => drawer.current?.close()}
        >
          <Icon name="close" />
        </button>
        {children}
      </div>
    </dialog>
  );
}
