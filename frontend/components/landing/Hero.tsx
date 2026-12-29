"use client";

import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";

export function Hero({ onStartClick }: { onStartClick: () => void }) {
  const reduceMotion = useReducedMotion();
  return (
    <section id="how-it-works" className="max-w-[590px] py-2 text-left">
      <motion.div initial={reduceMotion ? false : { opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.34, delay: 0.06 }}>
        <p className="mb-6 inline-flex items-center gap-2.5 font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-[#4F46E5]">
          <span className="h-1.5 w-1.5 rounded-full bg-[#4F46E5]" /> Strategic intelligence, made clear
        </p>
        <h1 className="font-serif text-[49px] font-medium leading-[1.02] tracking-[-0.045em] text-[#151922] sm:text-[64px] xl:text-[72px]">
          Clarity today.<br /><span className="text-[#4F46E5]">Advantage tomorrow.</span>
        </h1>
      </motion.div>
      <motion.p initial={reduceMotion ? false : { opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.34, delay: 0.14 }} className="mt-6 max-w-[480px] text-[16px] leading-[1.75] text-[#64748B] sm:text-[17px]">
        Transform fragmented customer, competitor and market signals into evidence-backed business intelligence.
      </motion.p>
      <motion.div initial={reduceMotion ? false : { opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.34, delay: 0.22 }} className="mt-8 flex flex-wrap items-center gap-4">
        <Button onClick={onStartClick} className="h-11 rounded-lg px-5">Research my company <ArrowRight size={15} /></Button>
        <span className="text-xs text-[#64748B]">From scattered signals to strategic clarity.</span>
      </motion.div>
    </section>
  );
}
