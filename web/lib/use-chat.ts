"use client";

import { useEffect, useRef, useState } from "react";
import { call, request } from "./request";
import { readEvents } from "./sse";
import type { Card, Chat, Message, ToolTrace } from "./types";

type ChatEvent =
  | { event: "user"; data: Message }
  | { event: "text"; data: { delta: string } }
  | { event: "tool"; data: ToolTrace }
  | { event: "card"; data: Card }
  | {
      event: "done";
      data: Omit<Chat, "chat_id" | "messages"> & { message: Message };
    }
  | { event: "error"; data: { message: string } };

export type Say = { text: string } | { confirm: string };

// Messages the server has not stored yet have id 0.
const EMPTY_REPLY: Message = {
  id: 0,
  role: "assistant",
  text: "",
  tools: [],
  card: null,
  created_at: "",
};

export function useChat(initial: Chat) {
  const [chat, setChat] = useState(initial);
  // What is being waited for, or null when Genie is idle.
  const [busy, setBusy] = useState<"text" | "confirm" | "switch" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const isWorking = useRef(false);
  const hasActed = useRef(false);

  // The page can be older than the chat. Back shows it as it was when it was
  // first opened, and after a reload Genie may still be writing an answer.
  // biome-ignore lint/correctness/useExhaustiveDependencies: once, on arrival
  useEffect(() => {
    async function catchUp() {
      const stored = await call<Chat>("GET", "/api/chat").catch(() => null);
      // Whatever was sent from here in the meantime is newer than this.
      if (!stored || hasActed.current) return;
      setChat(stored);
      if (stored.messages.at(-1)?.role === "user")
        work("text", () => {
          setChat(withReply(stored));
          return findLateAnswer(stored.chat_id, 0);
        });
    }
    catchUp();
  }, []);

  // One thing at a time. A "yes" sent early could answer a question that the
  // person has not seen yet. Returns null if the job failed or was not started.
  async function work<Result>(
    what: NonNullable<typeof busy>,
    job: () => Promise<Result>,
  ): Promise<Result | null> {
    if (isWorking.current) return null;
    isWorking.current = true;
    hasActed.current = true;
    setBusy(what);
    setError(null);
    try {
      return await job();
    } catch (problem) {
      const stored = await stateOf(chat.chat_id);
      setChat((now) => stored ?? withoutUnsaved(now));
      setError((problem as Error).message);
      return null;
    } finally {
      isWorking.current = false;
      setBusy(null);
    }
  }

  // Runs one turn and returns the finished answer, or null if it failed.
  function send(say: Say): Promise<Message | null> {
    return work("confirm" in say ? "confirm" : "text", async () => {
      const { chat_id, messages } = chat;
      // 0 when no answer was on this screen yet. Then a "yes" answers nothing.
      const answer_to =
        messages.findLast(({ role }) => role === "assistant")?.id ?? 0;
      const said: Message[] =
        "text" in say ? [{ ...EMPTY_REPLY, role: "user", text: say.text }] : [];
      setChat(withReply({ ...chat, messages: [...messages, ...said] }));

      const wasOnline = navigator.onLine;
      const response = await request("POST", "/api/chat", {
        chat_id,
        answer_to,
        ...say,
      }).catch((problem: Error) => {
        // The server said no, or nothing left this device. In any other case the
        // message may have arrived, although the answer to it did not.
        if (problem.cause || !wasOnline) throw problem;
        return null;
      });
      if (response) {
        for await (const event of readEvents(response)) {
          const { event: name, data } = event as ChatEvent;
          if (name === "error") throw new Error(data.message);
          setChat((now) => apply(now, event as ChatEvent));
          if (name === "done") return data.message;
        }
      }
      return findLateAnswer(chat_id, answer_to);
    });
  }

  // The connection broke, but the server finishes the turn without us. Look a few
  // times for the answer it stores after the `previous` one.
  async function findLateAnswer(
    chatId: string,
    previous: number,
  ): Promise<Message> {
    for (const seconds of [1, 2, 4, 8]) {
      await new Promise((resolve) => setTimeout(resolve, seconds * 1000));
      const stored = await stateOf(chatId);
      if (!stored) continue;
      const last = stored.messages.at(-1);
      if ((last?.id ?? 0) === previous)
        throw new Error("Your message did not arrive. Please send it again.");
      if (last?.role === "assistant") {
        setChat(stored);
        return last;
      }
    }
    throw new Error(
      "The connection dropped, so the answer did not arrive. Look at your cart and your orders before you try again.",
    );
  }

  function startNew() {
    return work("switch", async () => {
      setChat(await call<Chat>("POST", "/api/chat/new"));
    });
  }

  // An earlier chat goes on where it stopped, with the rules said in it.
  function open(chatId: string) {
    return work("switch", async () => {
      setChat(await call<Chat>("GET", `/api/chat/${chatId}`));
    });
  }

  return { chat, busy, error, send, startNew, open };
}

// Not "/api/chat", which is the latest one: an earlier chat may be open.
function stateOf(chatId: string): Promise<Chat | null> {
  return call<Chat>("GET", `/api/chat/${chatId}`).catch(() => null);
}

function withReply(chat: Chat): Chat {
  return { ...chat, messages: [...chat.messages, EMPTY_REPLY] };
}

function withoutUnsaved(chat: Chat): Chat {
  return { ...chat, messages: chat.messages.filter(({ id }) => id !== 0) };
}

// The last message is the reply being written. `done` swaps it for the stored one.
function apply(chat: Chat, { event, data }: ChatEvent): Chat {
  const before = chat.messages.slice(0, -1);
  const reply = chat.messages[chat.messages.length - 1];
  switch (event) {
    case "user":
      return {
        ...chat,
        messages: [...before.filter((m) => m.id !== 0), data, reply],
      };
    case "text":
      return {
        ...chat,
        messages: [...before, { ...reply, text: reply.text + data.delta }],
      };
    case "tool":
      return {
        ...chat,
        messages: [...before, { ...reply, tools: upsert(reply.tools, data) }],
      };
    case "card":
      return { ...chat, messages: [...before, { ...reply, card: data }] };
    case "done":
      return {
        ...chat,
        messages: [...before, data.message],
        pending: data.pending,
        // Without a working model, simple rules take over in the middle of a chat.
        planner: data.planner,
      };
    default:
      return chat;
  }
}

function upsert(tools: ToolTrace[], tool: ToolTrace) {
  const isKnown = tools.some(({ id }) => id === tool.id);
  return isKnown
    ? tools.map((known) => (known.id === tool.id ? tool : known))
    : [...tools, tool];
}
