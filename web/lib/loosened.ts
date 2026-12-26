import type { Options, User } from "./types";

type Eater = Pick<User, "diet" | "allergens">;

const STRICTEST_FIRST = ["jain", "veg", "eggetarian", "nonveg"];

// What Genie would be allowed to suggest after this change and is not today.
// Empty when the change only makes things stricter.
export function loosened(before: Eater, after: Eater, options: Options) {
  const nameOf = (allergen: string) =>
    options.allergens.find(({ id }) => id === allergen)?.label ?? allergen;
  const changes = before.allergens
    .filter((allergen) => !after.allergens.includes(allergen))
    .map((allergen) => `Dishes with ${nameOf(allergen)}`);

  const isLooserDiet =
    STRICTEST_FIRST.indexOf(after.diet) > STRICTEST_FIRST.indexOf(before.diet);
  if (isLooserDiet) {
    const diet = options.diets.find(({ id }) => id === after.diet);
    changes.push(`${diet?.label ?? after.diet} food`);
  }
  return changes;
}
