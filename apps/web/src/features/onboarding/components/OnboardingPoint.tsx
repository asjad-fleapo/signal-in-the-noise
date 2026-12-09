import type { ReactNode } from "react";

interface Props {
  n: 1 | 2 | 3;
  label: string;
  title: string;
  children?: ReactNode;
}

/** One of the three "what this is" cards: a numbered label, a bold line and an optional sample. */
export default function OnboardingPoint({ n, label, title, children }: Props) {
  return (
    <li className="rounded-card bg-cream border border-line p-4">
      <p className="flex items-center gap-2 text-[12px] font-extrabold uppercase text-dost-deep">
        <span className="w-6 h-6 rounded-full bg-dost text-white grid place-items-center num" aria-hidden="true">
          {n}
        </span>
        {label}
      </p>
      <p className="mt-2 text-[16px] font-extrabold leading-snug">{title}</p>
      {children}
    </li>
  );
}
