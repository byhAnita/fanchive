// The one list of icons the app ships. A pack's `theme.icon` must name one of
// them; icons.test.ts checks the generated pack against this list (DESIGN 9.2 7a).
import type { ComponentType, SVGProps } from "react";
import { SNOWFLAKE_ARM_PATHS, SNOWFLAKE_ARMS, SNOWFLAKE_STROKE, SNOWFLAKE_VIEWBOX } from "./snowflake";

export type IconProps = Omit<SVGProps<SVGSVGElement>, "viewBox">;

/** Six arms, each with two pairs of branches; drawn in currentColor. */
export function Snowflake(props: IconProps) {
  return (
    <svg
      viewBox={SNOWFLAKE_VIEWBOX}
      fill="none"
      stroke="currentColor"
      strokeWidth={SNOWFLAKE_STROKE}
      strokeLinecap="round"
      aria-hidden="true"
      {...props}
    >
      {SNOWFLAKE_ARMS.map((angle) => (
        <g key={angle} transform={`rotate(${angle})`}>
          {SNOWFLAKE_ARM_PATHS.map((d) => (
            <path key={d} d={d} />
          ))}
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
