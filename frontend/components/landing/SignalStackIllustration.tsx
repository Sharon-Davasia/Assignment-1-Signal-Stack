"use client";

import { motion, useReducedMotion } from "framer-motion";
import { ArrowDownRight, ArrowRight, FileSearch, Layers3, Route } from "lucide-react";
import { SignalMark } from "@/components/brand/SignalMark";

const channels = [
  { label: "Customer signals", detail: "Needs & feedback", dot: "bg-[#0D9488]" },
  { label: "Competitor activity", detail: "Moves & positioning", dot: "bg-[#C58B32]" },
  { label: "Market developments", detail: "Industry & regulation", dot: "bg-[#3B6CB4]" },
  { label: "Internal context", detail: "Founder & documents", dot: "bg-[#8571B8]" },
];

/** An explanatory diagram, deliberately not a representation of live activity. */
export function SignalStackIllustration() {
  const reduceMotion = useReducedMotion();
  return (
    <motion.div id="signals" initial={reduceMotion ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, delay: 0.2 }} className="relative w-full max-w-[590px] justify-self-end">
      <div className="overflow-hidden rounded-2xl border border-[#DEE3EC] bg-white shadow-[0_22px_65px_rgba(30,41,59,0.07)]">
        <div className="flex items-center justify-between border-b border-[#E9ECF2] px-5 py-3.5 sm:px-6">
          <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-[#64748B]"><Layers3 size={14} className="text-[#4F46E5]" /> Intelligence flow</div>
          <span className="font-mono text-[10px] uppercase tracking-wider text-[#94A3B8]">Illustrative</span>
        </div>
        <div className="bg-[#FAFBFD] px-4 py-6 sm:px-6 sm:py-7">
          <div className="mb-3 flex items-center justify-between"><span className="font-mono text-[10px] font-semibold uppercase tracking-[0.13em] text-[#94A3B8]">01 / Inputs</span><span className="h-px flex-1 bg-[#E3E7EF] ml-4" /></div>
          <div className="grid grid-cols-2 gap-2">
            {channels.map((channel) => (
              <div key={channel.label} className="flex min-w-0 items-start gap-2.5 rounded-lg border border-[#E7EAF0] bg-white px-3 py-3">
                <span className={`mt-1 h-2 w-2 shrink-0 rounded-full ${channel.dot}`} />
                <div><p className="text-[12px] font-semibold leading-tight text-[#242B38]">{channel.label}</p><p className="mt-1 text-[11px] text-[#7B8798]">{channel.detail}</p></div>
              </div>
            ))}
          </div>
          <div className="relative mx-auto h-7 w-px bg-[#CCD3E2]"><span className="signal-flow-dot absolute left-1/2 top-0 h-1.5 w-1.5 -translate-x-1/2 rounded-full bg-[#4F46E5]" /></div>
          <div className="flex items-center justify-between rounded-xl bg-[#111827] px-4 py-3.5 text-white">
            <div className="flex items-center gap-3"><SignalMark size={31} /><div><p className="text-[13px] font-semibold">Signal Stack</p><p className="mt-0.5 text-[11px] text-[#A8B2C3]">Organise the evidence</p></div></div>
            <ArrowDownRight size={17} className="text-[#A5B4FC]" aria-hidden="true" />
          </div>
          <div className="relative mx-auto h-7 w-px bg-[#CCD3E2]" />
          <div className="grid grid-cols-3 divide-x divide-[#E4E8F0] rounded-xl border border-[#E7EAF0] bg-white px-1 py-3">
            {[
              { Icon: FileSearch, label: "Evidence", sub: "Review sources" },
              { Icon: Layers3, label: "Intelligence", sub: "Interpret signals" },
              { Icon: Route, label: "Decisions", sub: "Consider actions" },
            ].map(({ Icon, label, sub }) => (
              <div key={label} className="min-w-0 px-2 sm:px-3"><Icon size={15} className="mb-2 text-[#4F46E5]" aria-hidden="true" /><p className="text-[11px] font-semibold text-[#242B38] sm:text-xs">{label}</p><p className="mt-1 text-[10px] leading-tight text-[#7B8798]">{sub}</p></div>
            ))}
          </div>
        </div>
        <div className="flex items-center justify-between border-t border-[#E9ECF2] px-5 py-3 text-[11px] text-[#7B8798] sm:px-6"><span>From observation to action</span><span className="flex items-center gap-1 text-[#4F46E5]">Human review matters <ArrowRight size={12} /></span></div>
      </div>
    </motion.div>
  );
}
