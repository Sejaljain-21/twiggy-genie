"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { loosened } from "@/lib/loosened";
import { call, useRequest } from "@/lib/request";
import type { Options, User } from "@/lib/types";
import { AskDialog, ErrorNote } from "./controls";
import {
  BudgetField,
  EaterFields,
  Field,
  PlaceFields,
  readEater,
  readPlaceAndBudget,
} from "./fields";

type Profile = { name: string } & ReturnType<typeof readEater> &
  ReturnType<typeof readPlaceAndBudget>;

export function ProfileForm({
  user,
  options,
}: {
  user: User;
  options: Options;
}) {
  const router = useRouter();
  const { busy, error, run } = useRequest();
  const [saved, setSaved] = useState(false);
  // Changes that would allow more dishes wait here for a clear yes.
  const [asking, setAsking] = useState<Partial<Profile> | null>(null);
  const [refusals, setRefusals] = useState(0);

  const allows = (changes: Partial<Profile>) =>
    loosened(user, { ...user, ...changes }, options);

  function save(changes: Partial<Profile>) {
    run(async () => {
      await call("PATCH", "/api/me", changes);
      setAsking(null);
      setSaved(true);
      router.refresh();
    });
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const changes = changed(user, {
      name: String(form.get("name")),
      ...readEater(form),
      ...readPlaceAndBudget(form),
    });
    if (allows(changes).length > 0) setAsking(changes);
    else save(changes);
  }

  function logOut() {
    run(async () => {
      await call("POST", "/api/auth/logout");
      // A full page load, so nothing of this person stays in memory.
      location.assign("/");
    });
  }

  return (
    <>
      <form
        method="post"
        className="grid max-w-xl gap-6"
        onSubmit={onSubmit}
        onChange={() => setSaved(false)}
      >
        <Field
          label="Name"
          name="name"
          autoComplete="given-name"
          defaultValue={user.name}
          maxLength={40}
          required
        />
        <EaterFields
          // Shows what is saved again after a no, and after a save, because the
          // server puts allergies in its own words: milk is kept as dairy.
          key={`${refusals} ${user.diet} ${user.allergens}`}
          options={options}
          diet={user.diet}
          allergens={user.allergens}
        />
        <PlaceFields
          cities={options.cities}
          city={user.city}
          area={user.area}
          address={user.address}
        />
        <BudgetField budget={user.budget} />
        {!asking && <ErrorNote>{error}</ErrorNote>}
        <div className="flex flex-wrap items-center gap-4">
          <button type="submit" className="btn btn-main" aria-disabled={busy}>
            {busy ? "Saving" : "Save changes"}
          </button>
          <output>{saved && "Saved. Genie knows."}</output>
          <button
            type="button"
            className="link ml-auto"
            aria-disabled={busy}
            onClick={logOut}
          >
            Log out
          </button>
        </div>
      </form>

      {asking && (
        <AskDialog
          title="Let Genie suggest more?"
          yes="Yes, allow it"
          busy={busy}
          onYes={() => save(asking)}
          onNo={() => {
            setAsking(null);
            setRefusals(refusals + 1);
          }}
        >
          <p>If you save this, Genie can offer you:</p>
          <ul className="my-2 list-disc pl-5 font-medium text-ink">
            {allows(asking).map((change) => (
              <li key={change}>{change}</li>
            ))}
          </ul>
          <ErrorNote>{error}</ErrorNote>
        </AskDialog>
      )}
    </>
  );
}

// Only what differs from the profile the form was drawn with. The rest may have
// been changed in another tab, and an old form must not undo that.
function changed(user: User, form: Profile): Partial<Profile> {
  // An empty field is null here and "" there, and allergies have no order.
  const plain = (value: unknown) =>
    JSON.stringify(Array.isArray(value) ? value.toSorted() : value || null);
  const fields = Object.keys(form) as (keyof Profile)[];
  return Object.fromEntries(
    fields
      .filter((field) => plain(form[field]) !== plain(user[field]))
      .map((field) => [field, form[field]]),
  );
}
