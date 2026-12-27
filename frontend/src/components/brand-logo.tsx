import React from "react";
import { cn } from "@/lib/utils";

interface BrandLogoProps {
  size?: number;
  showWordmark?: boolean;
  className?: string;
  wordmarkClassName?: string;
  label?: string;
}

export function BrandLogo({
  size = 24,
  showWordmark = true,
  className,
  wordmarkClassName,
  label = "BhoroshaDesk",
}: BrandLogoProps) {
  return (
    <span className={cn("inline-flex items-center gap-2.5 shrink-0", className)}>
      <img
        src="/brand-logo.png"
        alt={showWordmark ? "" : label}
        aria-hidden={showWordmark ? true : undefined}
        width={size}
        height={size}
        className="shrink-0 rounded-[22%] object-contain"
        style={{ width: size, height: size }}
      />
      {showWordmark && <span className={wordmarkClassName}>{label}</span>}
    </span>
  );
}
