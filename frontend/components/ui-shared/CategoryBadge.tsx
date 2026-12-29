"use client";

import { FileText, Globe, Swords, Users } from "lucide-react";

import type { SourceCategory } from "@/lib/types";

const CATEGORY_MAP: Record<
  SourceCategory,
  { label: string; colorClass: string; Icon: typeof Users }
> = {
  customers: {
    label: "Customers",
    colorClass: "border-[#0D9488]/25 bg-[#0D9488]/10 text-[#0F766E]",
    Icon: Users,
  },
  competitors: {
    label: "Competitors",
    colorClass: "border-[#C58B32]/25 bg-[#C58B32]/10 text-[#875D1E]",
    Icon: Swords,
  },
  market: {
    label: "Market",
    colorClass: "border-[#3B6CB4]/25 bg-[#3B6CB4]/10 text-[#315B98]",
    Icon: Globe,
  },
  internal: {
    label: "Internal",
    colorClass: "border-[#8571B8]/25 bg-[#8571B8]/10 text-[#685497]",
    Icon: FileText,
  },
};

export function CategoryBadge({ category }: { category: SourceCategory }) {
  const cfg = CATEGORY_MAP[category];
  const Icon = cfg.Icon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${cfg.colorClass}`}
    >
      <Icon size={13} strokeWidth={1.75} aria-hidden="true" />
      {cfg.label}
    </span>
  );
}
