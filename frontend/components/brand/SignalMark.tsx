/** The Signal Stack mark: three streams converging on a single decision point. */
export function SignalMark({ className = "", size = 30 }: { className?: string; size?: number }) {
  return (
    <svg className={className} width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="#4F46E5" />
      <path d="M7 10h7l4 6h7M7 16h7M7 22h7l4-6" stroke="white" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="25" cy="16" r="2.3" fill="white" />
    </svg>
  );
}
