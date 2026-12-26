import type { Metadata } from "next";
import { ChatScreen } from "@/components/chat-screen";
import { get, requireUser } from "@/lib/server";
import type { Cart, Chat, OrderHistory, Suggestions } from "@/lib/types";

export const metadata: Metadata = { title: "Chat" };

export default async function ChatPage() {
  await requireUser("/chat");
  // Not awaited: ideas are nice to have, so they arrive when they are ready.
  const suggestions = get<Suggestions>("/api/suggestions").catch(() => null);
  const [chat, cart, { orders }] = await Promise.all([
    get<Chat>("/api/chat"),
    get<Cart>("/api/cart"),
    get<OrderHistory>("/api/orders"),
  ]);

  return (
    <ChatScreen
      initialChat={chat}
      initialLive={{ cart, orders }}
      suggestions={suggestions}
    />
  );
}
