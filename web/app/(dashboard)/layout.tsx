import Link from "next/link";

import { NavLinks } from "@/components/dashboard/nav";
import { Logo } from "@/components/landing/logo";
import { Wordmark } from "@/components/landing/wordmark";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <header className="sticky top-0 z-20 border-b border-taupe/10 bg-onyx/60 backdrop-blur-xl">
        <nav className="mx-auto flex max-w-5xl flex-wrap items-center gap-1 px-6 py-3">
          <Link href="/" aria-label="Veylith home" className="mr-auto flex items-center gap-3 rounded-lg hover:brightness-125">
            <Logo className="h-11 w-auto" weight={24} />
            <Wordmark className="hidden h-4 w-auto sm:block" />
          </Link>
          <NavLinks />
        </nav>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-6 pb-24 pt-12">{children}</main>
    </>
  );
}
