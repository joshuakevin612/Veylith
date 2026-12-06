import type { Metadata } from "next";
import { Suspense } from "react";

import { SignInError } from "./sign-in-error";

export const metadata: Metadata = { title: "Sign in · Veylith" };

export default function LoginPage() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-6 px-4 text-center">
      <h1 className="text-3xl font-semibold tracking-tight">Sign in to Veylith</h1>
      <p className="max-w-md text-zinc-600 dark:text-zinc-400">
        Veylith reads your repositories and installs a push webhook on the ones you pick.
        Scanned code is only read as text, never run.
      </p>
      <Suspense>
        <SignInError />
      </Suspense>
      {/* A full page load: this route belongs to the API, not to Next.js. */}
      <a
        href="/api/auth/github/login"
        className="rounded-md bg-zinc-900 px-4 py-2 font-medium text-white hover:bg-zinc-700 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
      >
        Sign in with GitHub
      </a>
    </main>
  );
}
