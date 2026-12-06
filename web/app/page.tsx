import Link from "next/link";
import { ApiStatus } from "@/components/api-status";

export default function Home() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-4 px-4 text-center">
      <h1 className="text-4xl font-semibold tracking-tight">Veylith</h1>
      <p className="max-w-md text-zinc-600 dark:text-zinc-400">
        Continuous security scanning for your GitHub repositories.
      </p>
      <div className="flex gap-3">
        <Link href="/login" className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white dark:bg-zinc-100 dark:text-zinc-900">
          Sign in with GitHub
        </Link>
        <Link href="/dashboard" className="rounded-md border border-zinc-300 px-4 py-2 text-sm font-medium dark:border-zinc-700">
          Dashboard
        </Link>
      </div>
      <ApiStatus />
    </main>
  );
}
