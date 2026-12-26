import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { GuestOrder } from "@/components/guest-order";
import { find, get } from "@/lib/server";
import type { GroupPage, Options } from "@/lib/types";

type Props = PageProps<"/g/[code]">;

async function findGroup({ params }: Props) {
  const code = encodeURIComponent((await params).code);
  return find<GroupPage>(`/api/group/${code}`);
}

// This is what a chat app shows when the link is pasted into it.
export async function generateMetadata(props: Props): Promise<Metadata> {
  const group = await findGroup(props);
  return {
    title: group
      ? `${group.host_name} is ordering from ${group.restaurant.name}`
      : "Group order",
    description: "Add what you want to eat. You do not need an account.",
    robots: { index: false },
  };
}

export default async function GroupOrderPage(props: Props) {
  const group = await findGroup(props);
  if (!group) notFound();
  const options = await get<Options>("/api/options");
  const { code } = await props.params;

  return <GuestOrder code={code} initialGroup={group} options={options} />;
}
