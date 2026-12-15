import Link from "next/link";
import LandingDemo from "@/components/LandingDemo";
import { StatusDot } from "@/components/fleet";
import { Lockup, Logo, LogoMark } from "@/components/Logo";
import type { VehicleStatus } from "@/lib/api";

const STATUSES: { s: VehicleStatus; name: string; rule: string }[] = [
  {
    s: "moving",
    name: "Moving",
    rule: "The tracker is online and reporting 3 km/h or more. Anything slower is treated as GPS drift.",
  },
  {
    s: "idling",
    name: "Idling",
    rule: "Stationary with the ignition reported on. Only possible when the tracker reports ignition; without it the vehicle shows as parked.",
  },
  {
    s: "parked",
    name: "Parked",
    rule: "Online and stationary, with ignition off or not reported.",
  },
  {
    s: "offline",
    name: "Offline",
    rule: "Traccar says the device is offline. You see when it last reported, not a position we pretend is current.",
  },
];

export default function Home() {
  return (
    <div className="min-h-screen">
      <header className="border-b border-line">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-6">
          <Logo />
          <nav className="flex items-center gap-6 text-sm">
            <a href="#statuses" className="hidden text-muted hover:text-fg sm:inline">
              Statuses
            </a>
            <a href="#fuel" className="hidden text-muted hover:text-fg sm:inline">
              Fuel
            </a>
            <a href="#setup" className="hidden text-muted hover:text-fg sm:inline">
              Setup
            </a>
            <Link href="/login" className="rounded bg-gold px-3 py-1.5 font-medium text-black hover:bg-gold-300">
              Sign in
            </Link>
          </nav>
        </div>
      </header>

      <main>
        <section className="relative mx-auto max-w-6xl overflow-hidden px-6 pb-10 pt-16">
          <LogoMark size={400} className="pointer-events-none absolute -right-10 top-8 hidden opacity-[0.06] lg:block" />
          <p className="font-brand text-sm font-semibold uppercase tracking-[0.22em] text-cream/80">
            Fleet telematics <span className="text-gold">+</span> Transport ERP
          </p>
          <h1 className="relative mt-4 max-w-3xl font-brand text-5xl font-bold leading-[1.02] text-cream sm:text-7xl">
            Every vehicle on one map, updated as it reports.
          </h1>
          <p className="relative mt-6 max-w-2xl text-lg leading-relaxed text-muted">
            Intrafleet reads the GPS trackers already fitted to your vans, trucks and cars through Traccar, and shows
            position, speed, heading and ignition for each one. Your dispatchers see your fleet and no one else&apos;s.
          </p>
          <div className="relative mt-8 flex flex-wrap items-center gap-5 text-sm">
            <Link href="/login" className="rounded bg-gold px-5 py-2.5 font-semibold text-black hover:bg-gold-300">
              Sign in to your fleet
            </Link>
            <a href="#statuses" className="text-muted underline-offset-4 hover:text-fg hover:underline">
              What the colours mean
            </a>
          </div>
        </section>

        <section aria-label="Live demo" className="mx-auto max-w-6xl px-6">
          <LandingDemo />
        </section>

        <section id="statuses" className="mx-auto max-w-6xl scroll-mt-16 px-6 py-24">
          <div className="grid gap-10 lg:grid-cols-[1fr_2fr]">
            <div>
              <h2 className="font-brand text-4xl font-bold leading-none text-cream">A status is a rule, not a guess</h2>
              <p className="mt-3 text-muted">
                Each colour on the map comes from what the tracker actually reported. If a tracker can&apos;t report
                something, we say so instead of filling the gap.
              </p>
            </div>
            <dl className="divide-y divide-line border-y border-line">
              {STATUSES.map(({ s, name, rule }) => (
                <div key={s} className="grid gap-2 py-4 sm:grid-cols-[140px_1fr]">
                  <dt className="flex items-center gap-2 font-medium">
                    <StatusDot status={s} className="h-2.5 w-2.5" />
                    {name}
                  </dt>
                  <dd className="text-sm leading-relaxed text-muted">{rule}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        <section id="fuel" className="scroll-mt-16 border-y border-line bg-panel">
          <div className="mx-auto grid max-w-6xl gap-10 px-6 py-24 lg:grid-cols-[1fr_2fr]">
            <div>
              <h2 className="font-brand text-4xl font-bold leading-none text-cream">Fuel figures say where they came from</h2>
              <p className="mt-3 text-muted">
                A receipt, a sensor reading and an estimate are different things. Every fuel number is labelled with its
                source.
              </p>
            </div>
            <div className="grid gap-8 sm:grid-cols-2">
              <div>
                <h3 className="text-sm font-medium">You get</h3>
                <ul className="mt-3 space-y-3 text-sm leading-relaxed text-muted">
                  <li>Fuel purchases your team records, totalled per vehicle and per currency.</li>
                  <li>Each figure marked as purchased, measured or estimated.</li>
                  <li>Spend for the last 30 days on the dashboard, next to the map.</li>
                </ul>
              </div>
              <div>
                <h3 className="text-sm font-medium">You won&apos;t get</h3>
                <ul className="mt-3 space-y-3 text-sm leading-relaxed text-muted">
                  <li>Totals that add different currencies together, or an exchange rate we made up.</li>
                  <li>An estimate shown as if a sensor measured it.</li>
                  <li>A zero where a device simply has no data. That reads &ldquo;Unavailable&rdquo;.</li>
                </ul>
              </div>
            </div>
          </div>
        </section>

        <section id="setup" className="mx-auto max-w-6xl scroll-mt-16 px-6 py-24">
          <h2 className="font-brand text-4xl font-bold leading-none text-cream">Getting your fleet on the map</h2>
          <ol className="mt-10 grid gap-px overflow-hidden rounded-md border border-line bg-line sm:grid-cols-3">
            {[
              ["Trackers", "Use the GPS units you already have, as long as Traccar supports their protocol. Most common models are."],
              ["Vehicles", "Add each vehicle with its registration and the ID of the tracker fitted to it."],
              ["Live", "Positions start appearing as soon as the trackers report. Your team signs in and sees them."],
            ].map(([title, body], i) => (
              <li key={title} className="bg-bg p-6">
                <span className="font-mono text-xs text-gold">0{i + 1}</span>
                <h3 className="mt-2 font-medium">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-muted">{body}</p>
              </li>
            ))}
          </ol>
          <p className="mt-8 max-w-2xl text-sm leading-relaxed text-muted">
            Each company&apos;s vehicles sit in a separate account. A tracker can belong to only one company, and asking
            for another company&apos;s vehicle returns &ldquo;not found&rdquo;, so nothing about it leaks.
          </p>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-col gap-8 px-6 py-12 sm:flex-row sm:items-end sm:justify-between">
          <Lockup size={84} />
          <div className="flex items-center gap-6 text-xs text-muted">
            <span>© {new Date().getFullYear()} Intrafleet Tech</span>
            <Link href="/login" className="hover:text-fg">
              Sign in
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
