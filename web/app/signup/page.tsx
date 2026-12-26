import type { Metadata } from "next";
import Link from "next/link";
import { SignupForm } from "@/components/auth-forms";
import { FormPage } from "@/components/form-page";
import { nextPath } from "@/lib/next-path";
import { get } from "@/lib/server";
import type { Options } from "@/lib/types";

export const metadata: Metadata = { title: "Create an account" };

export default async function SignupPage({
  searchParams,
}: PageProps<"/signup">) {
  const next = nextPath((await searchParams).next);
  const options = await get<Options>("/api/options");

  return (
    <FormPage title="Tell Genie how you eat">
      <p className="-mt-3 mb-6 text-soft">
        It keeps to this on every order, wherever you order from.
      </p>
      <SignupForm next={next} options={options} />
      <p className="mt-6">
        Been here before?{" "}
        <Link href={`/login?next=${encodeURIComponent(next)}`} className="link">
          Log in
        </Link>
      </p>
    </FormPage>
  );
}
