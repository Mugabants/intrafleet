import Link from "next/link";

const GOLD = "#d3af37";
const CREAM = "#f3f0e7";

/**
 * The Intrafleet pin: a location pin carrying a road that reads as a "1",
 * standing on a stacked base. Redrawn as vector from the brand logo.
 * `animated` runs the centre-line dashes down the road (used for loading states).
 */
export function LogoMark({
  size = 32,
  animated = false,
  base = true,
  className = "",
  title,
}: {
  /** px number, or any CSS length such as "1.6em" */
  size?: number | string;
  animated?: boolean;
  base?: boolean;
  className?: string;
  title?: string;
}) {
  const h = base ? 122 : 100;
  return (
    <svg
      viewBox={`0 0 100 ${h}`}
      style={{ height: typeof size === "number" ? `${size}px` : size, width: "auto", flex: "none" }}
      className={className}
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
    >
      {title && <title>{title}</title>}
      <defs>
        <clipPath id="if-road">
          <path d="M43.3 16.5h11.4L65 70H35z" />
        </clipPath>
      </defs>
      {/* pin */}
      <path
        d="M50 97C38 82 11 66 11 42a39 39 0 0 1 78 0c0 24-27 40-39 55z"
        fill={GOLD}
      />
      {/* road, with the flag stroke that makes it a "1" */}
      <path d="M43.3 16.5h11.4L65 70H35zM43.3 16.5 22.5 28.5v9.5l20.8-10.2z" fill="#0b0b0a" />
      <g clipPath="url(#if-road)" fill={GOLD}>
        <g className={animated ? "if-dashes" : undefined}>
          {[-14, 0, 14, 28, 42].map((y, i) => {
            const w = 3.2 + i * 0.8;
            return <rect key={y} x={49.6 - w / 2} y={22 + y} width={w} height={5 + i * 1.1} />;
          })}
        </g>
      </g>
      {base && (
        <g fill="none" stroke={GOLD} strokeWidth="3.2" strokeLinejoin="round">
          <path d="M50 92.5 77 101 50 109.5 23 101z" fill="#0b0b0a" />
          <path d="M23 108 50 116.5 77 108" opacity=".55" />
          <path d="M27 114.5 50 121.5 73 114.5" opacity=".25" />
        </g>
      )}
    </svg>
  );
}

/** INTRAFLEETTECH wordmark, optional tagline. Set in Barlow Condensed like the brand logo. */
export function Wordmark({ tagline = false, className = "" }: { tagline?: boolean; className?: string }) {
  return (
    <span className={`flex flex-col leading-none ${className}`}>
      <span className="font-brand font-bold uppercase tracking-[0.02em]">
        <span style={{ color: GOLD }}>Intrafleet</span>
        <span style={{ color: CREAM }}>Tech</span>
      </span>
      {tagline && (
        <span className="mt-[0.45em] whitespace-nowrap font-brand text-[0.34em] font-semibold uppercase tracking-[0.24em] text-cream">
          Fleet telematics <span style={{ color: GOLD }}>+</span> Transport ERP
        </span>
      )}
    </span>
  );
}

/** Header-sized lockup: pin + wordmark on one line, links home. */
export function Logo({ href = "/", size = 30 }: { href?: string; size?: number }) {
  return (
    <Link href={href} aria-label="Intrafleet Tech home" className="flex items-center gap-2.5">
      <LogoMark size={size} base={false} />
      <Wordmark className="text-[22px]" />
    </Link>
  );
}

/** Full brand lockup as in the logo file: pin on its base, wordmark, tagline. */
export function Lockup({ size = 96, className = "" }: { size?: number; className?: string }) {
  return (
    // Everything is sized in em off one font-size, capped by viewport width so it fits a phone.
    <div className={`flex items-center gap-[0.22em] ${className}`} style={{ fontSize: `min(${size * 0.62}px, 8.2vw)` }}>
      <LogoMark size="1.61em" title="Intrafleet Tech" />
      <Wordmark tagline />
    </div>
  );
}
