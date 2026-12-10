// Which mode this build is (DESIGN 11.2), fixed at build time. Static mode:
// VITE_STATIC_DATA names the archive file under the app's base path, and every
// call is answered from that file. Otherwise the API at VITE_API_BASE.

/** The archive file's path under the base, e.g. "archive.json"; null in API mode. */
export const STATIC_DATA: string | null = import.meta.env.VITE_STATIC_DATA || null;

export const IS_STATIC = STATIC_DATA !== null;
