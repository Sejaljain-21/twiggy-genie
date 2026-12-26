import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { LoginForm, TryDemo } from "@/components/auth-forms";
import { FormPage } from "@/components/form-page";
import { nextPath } from "@/lib/next-path";
import { find } from "@/lib/server";
import type { User } from "@/lib/types";

export const metadata: Metadata = { title: "Log in" };

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const next = nextPath((await searchParams).next);
  if (await find<User>("/api/me")) redirect(next);

  return (
    <FormPage title="Welcome back">
      <LoginForm next={next} />
      <div className="mt-8 grid gap-2 border-t border-line pt-6">
        <p>
          New here?{" "}
          <Link
            href={`/signup?next=${encodeURIComponent(next)}`}
            className="link"
          >
            Create an account
          </Link>
        </p>
        <TryDemo next={next} className="btn-plain" />
      </div>
    </FormPage>
  );
}
