"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { loadMe } from "@/lib/api/client";

/** A link to sign in that turns into a link to the dashboard for someone already signed in. */
export function SignInLink({ className, children }: { className?: string; children: string }) {
  const [signedIn, setSignedIn] = useState(false);

  useEffect(() => {
    loadMe().then(
      () => setSignedIn(true),
      () => {},
    );
  }, []);

  return (
    <Link href={signedIn ? "/dashboard" : "/login"} className={className}>
      {signedIn ? "Open dashboard" : children}
    </Link>
  );
}
