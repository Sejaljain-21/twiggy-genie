"use client";

import { useRouter } from "next/navigation";
import type { FormEvent } from "react";
import { call, useRequest } from "@/lib/request";
import type { Options } from "@/lib/types";
import { ErrorNote } from "./controls";
import {
  BudgetField,
  EaterFields,
  Field,
  PlaceFields,
  readEater,
  readPlaceAndBudget,
} from "./fields";

// Runs an auth call for a form or button, then opens the page they came for.
function useSignIn(next: string) {
  const router = useRouter();
  const { busy, error, run } = useRequest();

  function signIn(path: string, body: unknown) {
    run(async () => {
      await call("POST", path, body);
      router.replace(next);
    });
  }
  return { busy, error, signIn };
}

export function TryDemo({
  next = "/chat",
  className = "btn-main",
}: {
  next?: string;
  className?: string;
}) {
  const { busy, error, signIn } = useSignIn(next);
  return (
    <div className="grid gap-2">
      <button
        type="button"
        className={`btn ${className}`}
        aria-disabled={busy}
        onClick={() => signIn("/api/auth/demo", {})}
      >
        {busy ? "Opening the demo" : "Try the demo"}
      </button>
      <ErrorNote>{error}</ErrorNote>
    </div>
  );
}

export function LoginForm({ next }: { next: string }) {
  const { busy, error, signIn } = useSignIn(next);

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    signIn("/api/auth/login", {
      email: form.get("email"),
      password: form.get("password"),
    });
  }

  // Without a method, a form that is sent before the scripts have loaded puts the
  // password in the address.
  return (
    <form method="post" className="grid gap-5" onSubmit={onSubmit}>
      <Field
        label="Email"
        name="email"
        type="email"
        autoComplete="email"
        required
      />
      <Field
        label="Password"
        name="password"
        type="password"
        autoComplete="current-password"
        required
      />
      <ErrorNote>{error}</ErrorNote>
      <button type="submit" className="btn btn-main" aria-disabled={busy}>
        {busy ? "Logging in" : "Log in"}
      </button>
    </form>
  );
}

export function SignupForm({
  next,
  options,
}: {
  next: string;
  options: Options;
}) {
  const { busy, error, signIn } = useSignIn(next);

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    signIn("/api/auth/signup", {
      name: form.get("name"),
      email: form.get("email"),
      password: form.get("password"),
      ...readEater(form),
      ...readPlaceAndBudget(form),
    });
  }

  return (
    <form method="post" className="grid gap-6" onSubmit={onSubmit}>
      <Field
        label="Your name"
        name="name"
        autoComplete="given-name"
        maxLength={40}
        required
      />
      <EaterFields options={options} />
      <PlaceFields cities={options.cities} />
      <BudgetField />
      <Field
        label="Email"
        name="email"
        type="email"
        autoComplete="email"
        hint="To log in next time."
        required
      />
      <Field
        label="Password"
        name="password"
        type="password"
        autoComplete="new-password"
        minLength={8}
        hint="At least 8 characters."
        required
      />
      <ErrorNote>{error}</ErrorNote>
      <button type="submit" className="btn btn-main" aria-disabled={busy}>
        {busy ? "Creating your account" : "Create account"}
      </button>
    </form>
  );
}
