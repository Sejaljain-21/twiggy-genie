import Link from "next/link";
import { FormPage } from "@/components/form-page";

export default function NotFound() {
  return (
    <FormPage title="This is not on the menu">
      <p className="mb-6">
        The page does not exist, or the link has run out. If a friend sent it,
        ask them for a new one.
      </p>
      <Link href="/" className="btn btn-main">
        Go to Twiggy
      </Link>
    </FormPage>
  );
}
