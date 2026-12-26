"use client";

import { type ComponentProps, useState } from "react";
import type { Diet, Options } from "@/lib/types";

export function Field({
  label,
  hint,
  ...input
}: ComponentProps<"input"> & { label: string; hint?: string }) {
  return (
    <label className="grid content-start gap-1.5">
      <span className="font-medium">{label}</span>
      <input className="field" {...input} />
      {hint && <span className="text-sm text-soft">{hint}</span>}
    </label>
  );
}

// What someone eats and must never be given. Used when signing up, in the
// profile, and by friends joining a group order.
export function EaterFields({
  options,
  diet,
  allergens = [],
}: {
  options: Options;
  diet?: Diet;
  allergens?: string[];
}) {
  const known = options.allergens.map(({ id }) => id);
  const others = allergens.filter((allergen) => !known.includes(allergen));

  return (
    <>
      <fieldset>
        <legend className="mb-1.5 font-medium">What do you eat?</legend>
        <div className="flex flex-wrap gap-2">
          {options.diets.map(({ id, label }) => (
            <label key={id} className="chip">
              <input
                type="radio"
                name="diet"
                value={id}
                defaultChecked={id === diet}
                required
                className="sr-only"
              />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend className="mb-1.5 font-medium">
          Is there anything you are allergic to?
        </legend>
        <div className="mb-3 flex flex-wrap gap-2">
          {options.allergens.map(({ id, label }) => (
            <label key={id} className="chip">
              <input
                type="checkbox"
                name="allergens"
                value={id}
                defaultChecked={allergens.includes(id)}
                className="sr-only"
              />
              {label}
            </label>
          ))}
        </div>
        <Field
          label="Anything else?"
          name="other_allergens"
          defaultValue={others.join(", ")}
          placeholder="Sesame, mushroom"
          hint="Put a comma between them. The menus do not label these, so Genie can only check the dish names."
        />
      </fieldset>
    </>
  );
}

export function readEater(form: FormData) {
  const others = String(form.get("other_allergens"))
    .split(",")
    .map((word) => word.trim().toLowerCase())
    .filter(Boolean);
  return {
    diet: form.get("diet") as Diet,
    allergens: [...form.getAll("allergens").map(String), ...others],
  };
}

export function PlaceFields({
  cities,
  city,
  area,
  address,
}: {
  cities: Options["cities"];
  city?: string;
  area?: string;
  address?: string;
}) {
  const [chosen, setChosen] = useState(city ?? cities[0].name);
  const areas = cities.find(({ name }) => name === chosen)?.areas ?? [];

  return (
    <>
      <div className="grid gap-5 sm:grid-cols-2">
        <label className="grid gap-1.5">
          <span className="font-medium">City</span>
          <select
            name="city"
            className="field"
            value={chosen}
            onChange={(event) => setChosen(event.target.value)}
          >
            {cities.map(({ name }) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
        <label className="grid gap-1.5">
          <span className="font-medium">Area</span>
          <select
            key={chosen}
            name="area"
            className="field"
            defaultValue={chosen === city ? area : ""}
          >
            <option value="">City centre</option>
            {areas.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
      </div>
      <Field
        label="Address"
        name="address"
        autoComplete="street-address"
        defaultValue={address}
        maxLength={120}
        placeholder="12, 5th Cross"
      />
    </>
  );
}

export function BudgetField({ budget }: { budget?: number | null }) {
  return (
    <Field
      label="Usual budget for an order"
      name="budget"
      type="number"
      inputMode="numeric"
      min={1}
      max={100_000}
      defaultValue={budget ?? ""}
      placeholder="500"
      hint="In rupees. Genie tells you when an order goes above it."
    />
  );
}

export function readPlaceAndBudget(form: FormData) {
  return {
    city: String(form.get("city")),
    area: String(form.get("area")) || null,
    address: String(form.get("address")).trim() || null,
    budget: Number(form.get("budget")) || null,
  };
}
