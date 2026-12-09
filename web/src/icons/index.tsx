// The one list of icons the app ships. A pack's `theme.icon` must name one of
// them; icons.test.ts checks the generated pack against this list (DESIGN 9.2 7a).
import type { ComponentType, SVGProps } from "react";

export type IconProps = Omit<SVGProps<SVGSVGElement>, "viewBox">;

const ARMS = [0, 60, 120, 180, 240, 300];

/** Six arms, each with two pairs of branches; drawn in currentColor. */
export function Snowflake(props: IconProps) {
  return (
    <svg
      viewBox="-12 -12 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
      aria-hidden="true"
      {...props}
    >
      {ARMS.map((angle) => (
        <g key={angle} transform={`rotate(${angle})`}>
          <path d="M0 0V-10.5" />
          <path d="M0 -4.5L-2.6 -7M0 -4.5L2.6 -7" />
          <path d="M0 -7.5L-1.8 -9.3M0 -7.5L1.8 -9.3" />
        </g>
      ))}
    </svg>
  );
}

export const ICONS: Record<string, ComponentType<IconProps>> = {
  snowflake: Snowflake,
};

export function iconFor(name: string): ComponentType<IconProps> | undefined {
  return ICONS[name];
}
