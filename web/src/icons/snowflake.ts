// The snowflake's geometry, shared by the React icon (icons/index.tsx) and the
// app icon SVG (pwa/icon.ts). Plain TypeScript, no React: vite.config.ts loads
// pwa/icon.ts through Node's own module loader.

/** Drawn in a -12..12 box around the centre. */
export const SNOWFLAKE_VIEWBOX = "-12 -12 24 24";
export const SNOWFLAKE_STROKE = 1.6;
export const SNOWFLAKE_ARMS = [0, 60, 120, 180, 240, 300] as const;
/** One arm pointing up, with two pairs of branches. */
export const SNOWFLAKE_ARM_PATHS = ["M0 0V-10.5", "M0 -4.5L-2.6 -7M0 -4.5L2.6 -7", "M0 -7.5L-1.8 -9.3M0 -7.5L1.8 -9.3"] as const;
/** Farthest point from the centre: the arm tip plus half the stroke. */
export const SNOWFLAKE_RADIUS = 10.5 + SNOWFLAKE_STROKE / 2;
