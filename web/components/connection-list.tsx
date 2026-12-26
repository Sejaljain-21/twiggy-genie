"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { clock, day } from "@/lib/format";
import { call } from "@/lib/request";
import type { Connection } from "@/lib/types";
import { AskButton } from "./controls";

export function ConnectionList({ connections }: { connections: Connection[] }) {
  const router = useRouter();

  return (
    <ul className="divide-y divide-line border-y border-line">
      {connections.map((connection) => (
        <li
          key={connection.id}
          className="flex items-center justify-between gap-4 py-2"
        >
          <div>
            <p className="font-semibold">{connection.label}</p>
            <p className="text-sm text-soft">
              {connection.last_used_at
                ? `Last used ${day(connection.last_used_at)} at ${clock(connection.last_used_at)}`
                : "Not used yet"}
              . Works until {day(connection.expires_at)}.
            </p>
          </div>
          <AskButton
            label="Disconnect"
            about={connection.label}
            title={`Disconnect ${connection.label}?`}
            detail="It can no longer search, order or see your orders. You can connect it again later."
            yes="Yes, disconnect"
            onYes={async () => {
              await call("DELETE", `/api/connections/${connection.id}`);
              router.refresh();
            }}
          />
        </li>
      ))}
    </ul>
  );
}

// People come back to this page after trying their assistant, so show what it
// did in the meantime.
export function RefreshOnReturn() {
  const router = useRouter();
  useEffect(() => {
    const refresh = () => router.refresh();
    window.addEventListener("focus", refresh);
    return () => window.removeEventListener("focus", refresh);
  }, [router]);
  return null;
}
