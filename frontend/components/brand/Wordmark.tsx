import Image from "next/image";
import Link from "next/link";

const DARK_LOGO = "/brand/Ipile1.png";
const WHITE_LOGO = "/brand/IPILE_logo_pure_white_gold.png";
const LOGO_ALT = "IPÌLẸ̀";

const sizeClass = {
  sm: "h-8 w-auto",
  md: "h-12 w-auto",
  lg: "h-16 w-auto md:h-20",
} as const;

type LogoTone = "auto" | "dark" | "light";

function LogoImages({
  tone,
  className,
  priority,
}: {
  tone: LogoTone;
  className: string;
  priority: boolean;
}) {
  if (tone === "dark") {
    return (
      <Image
        src={DARK_LOGO}
        alt={LOGO_ALT}
        width={1816}
        height={866}
        className={className}
        priority={priority}
      />
    );
  }

  if (tone === "light") {
    return (
      <Image
        src={WHITE_LOGO}
        alt={LOGO_ALT}
        width={1816}
        height={866}
        className={className}
        priority={priority}
      />
    );
  }

  return (
    <>
      <Image
        src={DARK_LOGO}
        alt={LOGO_ALT}
        width={1816}
        height={866}
        className={`ipile-logo-auto-dark ${className}`}
        priority={priority}
      />
      <Image
        src={WHITE_LOGO}
        alt={LOGO_ALT}
        width={1816}
        height={866}
        className={`ipile-logo-auto-light ${className}`}
        priority={priority}
      />
    </>
  );
}

export function Wordmark({
  href = "/",
  size = "md",
  tone = "auto",
  priority = false,
}: {
  href?: string;
  tone?: LogoTone;
  size?: "sm" | "md" | "lg";
  priority?: boolean;
}) {
  return (
    <Link
      href={href}
      className="inline-flex shrink-0 items-center"
      aria-label={LOGO_ALT}
    >
      <LogoImages
        tone={tone}
        className={`${sizeClass[size]} object-contain object-left`}
        priority={priority}
      />
    </Link>
  );
}
