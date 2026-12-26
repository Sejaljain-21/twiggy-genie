"use client";

import { FormPage } from "@/components/form-page";

export default function ErrorPage({ retry }: { retry: () => void }) {
  return (
    <FormPage title="The kitchen is not answering">
      <p className="mb-6">
        This page did not load. Your cart and your orders are not affected.
      </p>
      <button type="button" className="btn btn-main" onClick={retry}>
        Try again
      </button>
    </FormPage>
  );
}
