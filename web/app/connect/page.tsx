import type { Metadata } from "next";
import { ConnectionList, RefreshOnReturn } from "@/components/connection-list";
import { CopyField } from "@/components/controls";
import { Icon } from "@/components/icons";
import { Page } from "@/components/page";
import { TokenGuide } from "@/components/token-guide";
import { clock, day } from "@/lib/format";
import { get, requireUser } from "@/lib/server";
import type { AssistantCall, Connections } from "@/lib/types";

export const metadata: Metadata = { title: "Connect an assistant" };

export default async function ConnectPage() {
  await requireUser("/connect");
  const [{ mcp_url, connections }, { calls }] = await Promise.all([
    get<Connections>("/api/connections"),
    get<{ calls: AssistantCall[] }>("/api/activity"),
  ]);

  return (
    <Page here="/connect" title="Order from your own assistant">
      <RefreshOnReturn />
      <p className="mt-2 mb-10 max-w-2xl">
        Twiggy speaks MCP, so Claude, Cursor and others can search, fill your
        cart and order. Your diet, your allergies and the final yes work the
        same there as here.
      </p>

      <div className="grid gap-x-12 gap-y-10 lg:grid-cols-[3fr_2fr]">
        <div className="grid min-w-0 content-start gap-10">
          <section>
            <h2 className="mb-2 text-xl font-bold">Let it log in</h2>
            <p className="mb-3">
              In Claude, open Customize, Connectors, Add custom connector, and
              paste this address. Claude brings you back here to say yes. This
              needs a Twiggy that is on the internet, with https.
            </p>
            <CopyField label="Address for assistants" text={mcp_url} />
          </section>
          <section>
            <h2 className="mb-2 text-xl font-bold">Or give it a token</h2>
            <TokenGuide url={mcp_url} />
          </section>
        </div>

        <div className="grid content-start gap-10">
          <section>
            <h2 className="mb-2 text-xl font-bold">Connected</h2>
            {connections.length > 0 ? (
              <ConnectionList connections={connections} />
            ) : (
              <p className="text-soft">Nothing is connected yet.</p>
            )}
          </section>
          <section>
            <h2 className="mb-2 text-xl font-bold">Recent activity</h2>
            {calls.length > 0 ? (
              <ul className="divide-y divide-line border-y border-line">
                {calls.map((toolCall) => (
                  <Activity key={toolCall.id} toolCall={toolCall} />
                ))}
              </ul>
            ) : (
              <p className="text-soft">
                Every search, change and order that Genie or an assistant makes
                for you will be listed here.
              </p>
            )}
          </section>
        </div>
      </div>
    </Page>
  );
}

function Activity({ toolCall }: { toolCall: AssistantCall }) {
  return (
    <li className="flex gap-3 py-2.5">
      <Icon
        name={toolCall.ok ? "check" : "blocked"}
        className={`mt-0.5 size-5 ${toolCall.ok ? "text-soft" : "text-chilli"}`}
      />
      <div className="min-w-0">
        <p>{toolCall.summary}</p>
        <p className="text-sm text-soft">
          {toolCall.client}, {toolCall.tool}, {day(toolCall.at)} at{" "}
          {clock(toolCall.at)}
        </p>
      </div>
    </li>
  );
}
