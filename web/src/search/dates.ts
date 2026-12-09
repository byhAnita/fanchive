// Publish dates as fans read them: Beijing time, only as precise as the source
// knows (DESIGN 9.2 7c). The API sends UTC.

export type Precision = "exact" | "day" | "month" | "year" | "unknown";

const SHANGHAI = new Intl.DateTimeFormat("en-US", {
  timeZone: "Asia/Shanghai",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/**
 * `published_at` in Asia/Shanghai: "2008-10-07 20:38", "2008-10-07", "2008-10"
 * or "2008" by precision; null when unknown or unreadable. Built from parts, so
 * the shape does not depend on the browser's locale data.
 */
export function shanghaiDate(iso: string, precision: string): string | null {
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) {
    return null;
  }
  const part: Record<string, string> = {};
  for (const { type, value } of SHANGHAI.formatToParts(when)) {
    part[type] = value;
  }
  const day = `${part.year}-${part.month}-${part.day}`;
  switch (precision) {
    case "exact":
      return `${day} ${part.hour}:${part.minute}`;
    case "day":
      return day;
    case "month":
      return `${part.year}-${part.month}`;
    case "year":
      return part.year ?? null;
    default:
      return null;
  }
}
