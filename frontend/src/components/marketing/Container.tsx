import type { ReactNode } from "react";

/** The page's content width and gutters (marketing-page §5): 20px phone, 32px tablet, 48px laptop, at most 1200 wide. */
export default function Container({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`mx-auto w-full max-w-[1200px] px-5 sm:px-8 lg:px-12 ${className}`}>{children}</div>;
}
