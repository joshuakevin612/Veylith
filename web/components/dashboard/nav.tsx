"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense } from "react";

const LINKS = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/connect", label: "Connect" },
  { href: "/settings", label: "Settings" },
];

function Links({ path }: { path: string }) {
  return LINKS.map(({ href, label }) => {
    const here = path.startsWith(href);
    return (
      <Link key={href} href={href} aria-current={here ? "page" : undefined}
        className={`rounded-full px-3.5 py-1.5 text-sm transition-colors ${
          here ? "bg-taupe/20 text-porcelain" : "text-taupe hover:text-porcelain"}`}>
        {label}
      </Link>
    );
  });
}

function CurrentLinks() {
  return <Links path={usePathname()} />;
}

export function NavLinks() {
  return (
    <Suspense fallback={<Links path="" />}>
      <CurrentLinks />
    </Suspense>
  );
}
