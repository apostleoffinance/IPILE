import Image from "next/image";

const DARK_LOGO = "/brand/Ipile1.png";
const WHITE_LOGO = "/brand/IPILE_logo_pure_white_gold.png";
const LOGO_ALT = "IPÌLẸ̀. The financial foundation for households everywhere";

type LogoTone = "auto" | "dark" | "light";

const sizeClass = {
  sm: "h-10 w-auto max-w-[160px]",
  md: "h-14 w-auto max-w-[240px]",
  lg: "h-auto w-full max-w-md",
} as const;

export function BrandMark({
  size = "md",
  variant = "auto",
  priority = false,
}: {
  variant?: LogoTone;
  showTagline?: boolean;
  size?: "sm" | "md" | "lg";
  priority?: boolean;
}) {
  const className = `${sizeClass[size]} object-contain`;
  const imagePriority = priority || size === "lg";

  if (variant === "dark") {
    return (
      <div className="inline-flex">
        <Image
          src={DARK_LOGO}
          alt={LOGO_ALT}
          width={1816}
          height={866}
          className={className}
          priority={imagePriority}
        />
      </div>
    );
  }

  if (variant === "light") {
    return (
      <div className="inline-flex">
        <Image
          src={WHITE_LOGO}
          alt={LOGO_ALT}
          width={1816}
          height={866}
          className={className}
          priority={imagePriority}
        />
      </div>
    );
  }

  return (
    <div className="inline-flex">
      <Image
        src={DARK_LOGO}
        alt={LOGO_ALT}
        width={1816}
        height={866}
        className={`ipile-logo-auto-dark ${className}`}
        priority={imagePriority}
      />
      <Image
        src={WHITE_LOGO}
        alt={LOGO_ALT}
        width={1816}
        height={866}
        className={`ipile-logo-auto-light ${className}`}
        priority={imagePriority}
      />
    </div>
  );
}
