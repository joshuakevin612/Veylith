"use client";

import { usePathname } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";

import { WireSphere } from "@/components/landing/wire-sphere";

const MIN_MS = 1700; // ring first, then the sphere forms inside it
const MAX_MS = 8000; // never trap the user behind the loader

function Loader() {
  const pathname = usePathname();
  const [from, setFrom] = useState<string | null>(null);
  const started = useRef(0);

  useEffect(() => {
    function onClick(event: MouseEvent) {
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const link = (event.target as Element).closest("a");
      if (!link || link.target === "_blank" || link.hasAttribute("download")) return;
      const url = new URL(link.href, location.href);
      if (url.origin !== location.origin || url.pathname === location.pathname) return;
      if (url.pathname.startsWith("/api/")) return;
      started.current = performance.now();
      setFrom(location.pathname);
    }
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, []);

  useEffect(() => {
    if (from === null) return;
    const wait = pathname === from ? MAX_MS : MIN_MS;
    const timer = setTimeout(() => setFrom(null), Math.max(0, wait - (performance.now() - started.current)));
    return () => clearTimeout(timer);
  }, [from, pathname]);

  if (from === null) return null;
  return (
    <div role="status" className="fixed inset-0 z-50 flex flex-col items-center justify-center gap-4 bg-onyx">
      <WireSphere size={340} />
      <span className="sr-only">Loading page</span>
    </div>
  );
}

export function PageTransition() {
  return (
    <Suspense>
      <Loader />
    </Suspense>
  );
}
