import type { Metadata } from "next";
import Link from "next/link";
import { ConsentButtons } from "@/components/consent-buttons";
import { FormPage } from "@/components/form-page";
import { find, requireUser } from "@/lib/server";
import type { ConsentRequest } from "@/lib/types";

export const metadata: Metadata = { title: "Connect an assistant" };

// An assistant sent the visitor here to ask for access to their account.
export default async function AllowPage({
  searchParams,
}: PageProps<"/connect/allow">) {
  const id = encodeURIComponent(String((await searchParams).request));
  const user = await requireUser(`/connect/allow?request=${id}`);
  const request = await find<ConsentRequest>(`/api/oauth/requests/${id}`);

  if (!request) {
    return (
      <FormPage title="This request has run out">
        <p className="mb-6">
          Go back to your assistant and connect to Twiggy again.
        </p>
        <Link href="/connect" className="btn btn-plain">
          See what is connected
        </Link>
      </FormPage>
    );
  }

  const host = <b>{request.redirect_host}</b>;
  // Apps on this computer can have links of their own, like "cursor:".
  const isAppLink = request.redirect_host.endsWith(":");

  return (
    <FormPage title={`${request.client_name} wants to order food as you`}>
      <p>
        You are logged in as {user.email ?? `${user.name}, a demo account`}. If
        you allow it, {request.client_name} can:
      </p>
      <ul className="my-3 list-disc pl-5">
        <li>search restaurants and read menus</li>
        <li>change what is in your cart</li>
        <li>place an order you have seen, and cancel it</li>
        <li>see your past orders</li>
      </ul>
      <p>It cannot change your diet, allergies, budget or address.</p>
      <p className="my-6 rounded-lg bg-steel p-4">
        Allow sends you to{" "}
        {isAppLink ? (
          <>an app on this computer that opens {host} links</>
        ) : (
          <>
            {request.is_local && "an app on this computer, "}
            {host}
          </>
        )}
        . Only continue if you just asked for this.
      </p>
      <ConsentButtons id={id} client={request.client_name} />
    </FormPage>
  );
}
