// Made-up API responses for component tests (shapes from openapi.json).
import type { DocumentOut, SearchPage, SearchResult, SourceOut } from "../api/client";

export const SOURCES: SourceOut[] = [
  {
    source_key: "blog",
    name: { zh: "blog-zh", en: "Blog A" },
    platform: "sina_blog",
    role: "idol",
    documents: 45,
    first: "2007-03-16",
    last: "2008-10-07",
    years: [
      { year: 2007, documents: 25 },
      { year: 2008, documents: 20 },
    ],
  },
  {
    source_key: "mirror",
    name: { zh: "mirror-zh", en: "Weibo B" },
    platform: "weibo",
    role: "idol",
    documents: 31,
    first: "2018-12-07",
    last: "2026-12-07",
    years: [
      { year: 2008, documents: 2 },
      { year: 2018, documents: 1 },
      { year: 2026, documents: 28 },
    ],
  },
];

export function result(overrides: Partial<SearchResult> = {}): SearchResult {
  return {
    id: "00000000-0000-0000-0000-000000000001",
    title: null,
    snippet: { segments: [{ text: "plain", hit: false }], cut_before: false, cut_after: false },
    published_at: "2008-10-07T12:38:00Z",
    date_precision: "exact",
    platform: "sina_blog",
    source_key: "blog",
    role: "idol",
    url: "https://blog.example/1",
    archive_url: null,
    image_count: 0,
    video_count: 0,
    ...overrides,
  };
}

export function page(results: SearchResult[], overrides: Partial<SearchPage> = {}): SearchPage {
  return { total: results.length, page: 1, page_size: 20, results, ...overrides };
}

export function documentOut(overrides: Partial<DocumentOut> = {}): DocumentOut {
  return {
    id: "00000000-0000-0000-0000-000000000002",
    title: "Title",
    text: "First line\nsecond line\n\nNext paragraph",
    text_withheld: false,
    published_at: "2008-10-07T12:38:00Z",
    date_precision: "exact",
    platform: "sina_blog",
    source_key: "blog",
    role: "idol",
    lang: "zh",
    url: "https://blog.example/2",
    archive_url: null,
    via: null,
    is_featured: false,
    author_name: "Author",
    media: [],
    prev_id: "00000000-0000-0000-0000-000000000001",
    next_id: "00000000-0000-0000-0000-000000000003",
    ...overrides,
  };
}
