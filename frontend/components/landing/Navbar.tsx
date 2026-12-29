"use client";

import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import { ArrowUpRight } from "lucide-react";
import { SignalMark } from "@/components/brand/SignalMark";

const NAV_ITEMS = [
  { label: "How it works", href: "#how-it-works" },
  { label: "Signals", href: "#signals" },
  { label: "Sources", href: "#sources" },
];

export function Navbar({ onScrollToSetup }: { onScrollToSetup: () => void }) {
  const reduceMotion = useReducedMotion();
  return (
    <motion.header
      initial={reduceMotion ? false : { opacity: 0, y: -10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
      className="sticky top-0 z-30 mx-auto w-full max-w-[1320px] bg-[#F8F9FC]"
    >
      <nav aria-label="Primary navigation" className="flex h-[76px] items-center justify-between gap-4 border-b border-[#E2E6ED]">
        <Link href="/" aria-label="Signal Stack home" className="focus-ring flex shrink-0 items-center gap-2.5 rounded-md text-[#151922] no-underline">
          <SignalMark size={32} />
          <span className="text-[15px] font-semibold tracking-[-0.035em]">Signal Stack</span>
        </Link>
        <div className="hidden items-center gap-8 text-[13px] font-medium text-[#64748B] sm:flex">
          {NAV_ITEMS.map((item) => (
            <Link key={item.label} href={item.href} className="focus-ring rounded-md text-[#64748B] no-underline transition-colors hover:text-[#151922]">{item.label}</Link>
          ))}
        </div>
        <button type="button" onClick={onScrollToSetup} aria-label="Jump to company research setup" className="btn-motion focus-ring inline-flex h-9 items-center gap-2 rounded-lg bg-[#151922] px-3.5 text-xs font-semibold text-white transition-colors hover:bg-[#3730A3] sm:px-4">
          Start research <ArrowUpRight size={14} aria-hidden="true" />
        </button>
      </nav>
    </motion.header>
  );
}
