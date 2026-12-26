import type { Metadata } from "next";
import { Page } from "@/components/page";
import { ProfileForm } from "@/components/profile-form";
import { get, requireUser } from "@/lib/server";
import type { Options } from "@/lib/types";

export const metadata: Metadata = { title: "Profile" };

export default async function ProfilePage() {
  const user = await requireUser("/profile");
  const options = await get<Options>("/api/options");

  return (
    <Page here="/profile" title={user.name}>
      <p className="mt-1 mb-8 text-soft">
        {user.is_demo
          ? "This is a demo account. Nothing here is real, so change what you like."
          : user.email}
      </p>
      <ProfileForm user={user} options={options} />
    </Page>
  );
}
