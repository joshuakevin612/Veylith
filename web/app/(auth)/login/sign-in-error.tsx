"use client";

import { useSearchParams } from "next/navigation";

export function SignInError() {
  if (useSearchParams().get("error") !== "signin") return null;
  return (
    <p role="alert" className="rounded-md border border-red-300 px-3 py-2 text-sm text-red-700 dark:border-red-800 dark:text-red-400">
      Sign-in did not complete. Please try again.
    </p>
  );
}
