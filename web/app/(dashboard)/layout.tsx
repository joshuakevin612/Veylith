import Link from "next/link";

import { Wordmark } from "@/components/landing/wordmark";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <header className="border-b border-zinc-200 dark:border-zinc-800">
        <nav className="mx-auto flex max-w-4xl items-center gap-4 px-4 py-3">
          <Link href="/dashboard" className="flex items-center"><Wordmark className="h-4 w-auto" /></Link>
          <Link href="/dashboard" className="text-sm">Dashboard</Link>
          <Link href="/connect" className="text-sm">Connect repositories</Link>
          <Link href="/settings" className="text-sm">Settings</Link>
        </nav>
      </header>
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-6">{children}</main>
    </>
  );
}
