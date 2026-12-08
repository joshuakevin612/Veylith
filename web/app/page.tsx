import Link from "next/link";

import { DecipherTitle } from "@/components/landing/decipher-title";
import { FixDemo } from "@/components/landing/fix-demo";
import { HowItWorks } from "@/components/landing/how-it-works";
import { Logo } from "@/components/landing/logo";
import { ScanPrint } from "@/components/landing/scan-print";
import { Wordmark } from "@/components/landing/wordmark";

const PRIMARY =
  "rounded-full bg-linear-to-b from-[#e3d5c9] to-taupe px-7 py-3.5 text-sm font-medium text-onyx shadow-[inset_0_1px_0_rgba(248,244,240,0.7),0_12px_36px_-12px_rgba(177,159,145,0.7)] transition-[filter,transform] hover:scale-[1.03] hover:brightness-110 active:scale-95";
const SECTION = "mx-auto max-w-6xl px-6 py-28 md:py-40";
const H2 = "text-balance text-4xl font-light leading-[1.08] tracking-[-0.035em] md:text-6xl";
const LEAD = "max-w-xl text-pretty text-lg leading-8 text-sand";

const EXTRAS = [
  {
    title: "Know what changed",
    detail: "Every problem is marked as new, still there or fixed, so one push never buries you in old news.",
    wide: true,
  },
  {
    title: "Dismiss false alarms",
    detail: "Mark a finding as ignored or a false positive. It stays that way after the next scan.",
  },
  {
    title: "Checks on pull requests",
    detail: "Turn on scanning for every branch, and your pull requests show a Veylith check.",
  },
  {
    title: "Works with your stack",
    detail:
      "Libraries from npm, Yarn, pnpm, pip, Poetry, uv and Go. Code checks for Python, JavaScript and TypeScript.",
    wide: true,
  },
];

export default function Home() {
  return (
    <>
      <header className="sticky top-0 z-20 border-b border-taupe/10 bg-onyx/55 backdrop-blur-xl">
        <nav className="mx-auto flex max-w-6xl items-center gap-8 px-6 py-3 text-sm">
          <Link href="/" className="mr-auto flex items-center gap-3">
            <Logo className="h-10 w-auto" weight={8} />
            <Wordmark className="h-4 w-auto" />
          </Link>
          <a href="#how" className="hidden text-taupe transition-colors hover:text-porcelain sm:block">
            How it works
          </a>
          <Link href="/dashboard" className="text-taupe transition-colors hover:text-porcelain">
            Dashboard
          </Link>
          <Link href="/login" className="text-taupe transition-colors hover:text-porcelain">
            Sign in
          </Link>
        </nav>
      </header>

      <main>
        <section className="flex min-h-[calc(100svh-4rem)] flex-col items-center justify-center px-6 py-20 text-center">
          <DecipherTitle />
          <p className="metal mt-12 max-w-2xl text-balance text-3xl font-light leading-tight tracking-[-0.025em] md:text-4xl">
            Catch security mistakes the moment you push them.
          </p>
          <p className={`mt-6 ${LEAD}`}>
            Veylith watches your GitHub projects. Each time you push code, it looks for leaked passwords, risky
            libraries and unsafe code, then tells you what to fix.
          </p>
          <div className="mt-10 flex flex-wrap items-center justify-center gap-x-8 gap-y-4">
            <Link href="/login" className={PRIMARY}>
              Sign in with GitHub
            </Link>
            <a
              href="#how"
              className="text-sm underline decoration-taupe/50 underline-offset-8 hover:decoration-porcelain"
            >
              See how it works
            </a>
          </div>
        </section>

        <section id="how" className={`${SECTION} grid scroll-mt-16 grid-cols-1 gap-16 lg:grid-cols-2`}>
          <div className="lg:sticky lg:top-36 lg:self-start">
            <h2 className={H2}>Set it up once. It keeps watch.</h2>
            <p className={`mt-6 ${LEAD}`}>
              Think of it as a second pair of eyes that reads every change you send to GitHub, including the ones you
              push late at night.
            </p>
          </div>
          <HowItWorks />
        </section>

        <section className={SECTION}>
          <div className="mx-auto mb-16 flex max-w-3xl flex-col items-center text-center">
            <h2 className={H2}>Every push leaves a print. Veylith reads it.</h2>
            <p className={`mt-6 ${LEAD}`}>Three kinds of checks run on your code, and one number sums them up.</p>
          </div>
          <ScanPrint />
        </section>

        <section className={SECTION}>
          <h2 className={`${H2} max-w-2xl`}>Fix one and watch the score move.</h2>
          <p className={`mb-14 mt-6 ${LEAD}`}>This is an example, so press the button and see what happens.</p>
          <FixDemo />
        </section>

        <section className={SECTION}>
          <h2 className={`${H2} mb-14 max-w-2xl`}>Less noise, more done.</h2>
          <div className="grid gap-5 md:grid-cols-3">
            {EXTRAS.map((extra) => (
              <div key={extra.title} className={`glass p-8 sm:p-10 ${extra.wide ? "md:col-span-2" : ""}`}>
                <h3 className="text-2xl font-light tracking-tight">{extra.title}</h3>
                <p className="mt-4 max-w-md leading-7 text-sand">{extra.detail}</p>
              </div>
            ))}
          </div>
        </section>
      </main>

      <footer className="flex flex-col items-center px-6 pb-32 pt-24 text-center">
        <Logo className="h-32 w-auto" />
        <h2 className={`mt-10 max-w-xl ${H2}`}>Make your next push a safer one.</h2>
        <Link href="/login" className={`mt-10 ${PRIMARY}`}>
          Sign in with GitHub
        </Link>
      </footer>
    </>
  );
}
