"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, errorMessage } from "@/lib/api";
import { useDebounced } from "@/lib/hooks";
import { kindIcon, kindLabel, shortTitle } from "@/lib/format";
import type { FiltersOut, SearchResponse, SearchResult } from "@/lib/types";
import { Button, EmptyState, ErrorState, Icon, IconButton, Skeleton, cx } from "./ui";

interface ArchiveProps {
  jumpTo: (ms: number, lectureId?: string | null) => void;
}

const EXAMPLE_QUERIES = ["effective access time", "Belady anomaly", "slow start", "two-level page table"];

export function Archive({ jumpTo }: ArchiveProps) {
  const [query, setQuery] = useState("");
  const debounced = useDebounced(query, 320);
  const [course, setCourse] = useState("");
  const [type, setType] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [filters, setFilters] = useState<FiltersOut | null>(null);
  const [filtersError, setFiltersError] = useState<string | null>(null);
  const [results, setResults] = useState<SearchResponse | null>(null);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);
  const seq = useRef(0);

  const loadFilters = () => {
    setFiltersError(null);
    api
      .filters()
      .then(setFilters)
      .catch((err) => setFiltersError(errorMessage(err)));
  };

  useEffect(() => {
    loadFilters();
  }, []);

  const rangeInvalid = Boolean(dateFrom && dateTo && dateFrom > dateTo);
  const hasFilters = Boolean(course || type || dateFrom || dateTo);
  const trimmed = debounced.trim();

  useEffect(() => {
    const mySeq = ++seq.current;
    if (!trimmed || rangeInvalid) {
      setResults(null);
      setSearching(false);
      setError(null);
      return;
    }
    setSearching(true);
    setError(null);
    api
      .search({
        q: trimmed,
        course: course || undefined,
        type: type || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        limit: 40,
      })
      .then((res) => {
        if (seq.current !== mySeq) return;
        setResults(res);
      })
      .catch((err) => {
        if (seq.current !== mySeq) return;
        setError(errorMessage(err));
        setResults(null);
      })
      .finally(() => {
        if (seq.current === mySeq) setSearching(false);
      });
  }, [trimmed, course, type, dateFrom, dateTo, rangeInvalid, nonce]);

  const clearFilters = () => {
    setCourse("");
    setType("");
    setDateFrom("");
    setDateTo("");
  };

  const selectExample = (q: string) => {
    setQuery(q);
    // Run the example immediately rather than waiting for the debounce.
    window.setTimeout(() => {
      const el = document.querySelector<HTMLInputElement>("[data-archive-search]");
      el?.focus();
    }, 0);
  };

  const active = trimmed.length > 0 && !rangeInvalid;

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* Search header */}
      <div className="shrink-0 border-b border-line/80 px-6 pb-5 pt-6 sm:px-8">
        <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.04em] text-ink">Archive</h1>
        <p className="mt-1.5 text-[13.5px] leading-relaxed text-muted">
          Search every transcript line, formula and board note. Keyword and meaning are combined, so plain-language
          questions work too.
        </p>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            (document.activeElement as HTMLElement | null)?.blur();
          }}
          className="mt-5 flex h-[52px] items-center gap-3 rounded-full border border-line bg-card pl-5 pr-2 shadow-chip transition-colors focus-within:border-[#BDBBB5] focus-within:ring-2 focus-within:ring-ink/5"
        >
          <Icon name="search" size={21} className="text-muted" />
          <input
            data-archive-search
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search all lectures..."
            aria-label="Search all lectures"
            className="h-full min-w-0 flex-1 bg-transparent text-[15.5px] text-ink placeholder:text-muted/65 focus:outline-none focus-visible:outline-none"
            spellCheck={false}
            autoComplete="off"
            maxLength={500}
          />
          {searching ? <Icon name="progress_activity" size={18} spin className="mr-1" /> : null}
          {query ? <IconButton icon="close" label="Clear search" onClick={() => setQuery("")} /> : null}
          <button
            type="submit"
            className="hidden h-9 shrink-0 items-center rounded-full bg-primary px-4 text-[13px] font-medium text-onprimary transition-colors hover:bg-[#242424] sm:inline-flex"
          >
            Search
          </button>
        </form>

        <div className="mt-3.5 flex flex-wrap items-end gap-2.5">
          <FilterControl label="Course">
            <select
              value={course}
              onChange={(e) => setCourse(e.target.value)}
              className="bb-select h-10 w-full rounded-[11px] border border-line bg-card pl-3.5 text-[13px] text-ink focus:border-[#BDBBB5] focus:outline-none focus:ring-2 focus:ring-ink/10"
              aria-label="Filter by course"
            >
              <option value="">All courses</option>
              {(filters?.courses || []).map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </FilterControl>
          <FilterControl label="Type">
            <select
              value={type}
              onChange={(e) => setType(e.target.value)}
              className="bb-select h-10 w-full rounded-[11px] border border-line bg-card pl-3.5 text-[13px] text-ink focus:border-[#BDBBB5] focus:outline-none focus:ring-2 focus:ring-ink/10"
              aria-label="Filter by note type"
            >
              <option value="">All types</option>
              <option value="transcript">Transcript</option>
              <option value="formula">Formula</option>
              <option value="board">Board note</option>
            </select>
          </FilterControl>
          <FilterControl label="From">
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="h-10 w-[150px] rounded-[11px] border border-line bg-card px-3 text-[13px] text-ink focus:border-[#BDBBB5] focus:outline-none focus:ring-2 focus:ring-ink/10"
              aria-label="From date"
            />
          </FilterControl>
          <FilterControl label="To">
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="h-10 w-[150px] rounded-[11px] border border-line bg-card px-3 text-[13px] text-ink focus:border-[#BDBBB5] focus:outline-none focus:ring-2 focus:ring-ink/10"
              aria-label="To date"
            />
          </FilterControl>
          {hasFilters ? (
            <Button size="md" pill variant="ghost" icon="filter_alt_off" onClick={clearFilters} className="h-10">
              Clear filters
            </Button>
          ) : null}
        </div>
        {rangeInvalid ? (
          <p className="mt-2.5 flex items-center gap-1.5 text-[12.5px] text-error">
            <Icon name="error" size={14} />
            The “From” date is after the “To” date, so nothing can match. Adjust the dates to search.
          </p>
        ) : null}
        {filtersError ? (
          <p className="mt-2.5 flex items-center gap-1.5 text-[12.5px] text-muted">
            <Icon name="info" size={14} />
            Course list unavailable ({filtersError}).{" "}
            <button type="button" className="font-medium text-ink underline underline-offset-2" onClick={loadFilters}>
              Retry
            </button>
          </p>
        ) : null}
      </div>

      {/* Results */}
      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5 sm:px-8">
        {!active && !rangeInvalid ? (
          <div className="mx-auto max-w-[640px] py-8">
            <EmptyState
              icon="travel_explore"
              title="Search across your whole semester"
              body="Type a phrase, a formula name or a half-remembered idea. Archive blends exact keywords with semantic search over transcripts, formulas and board notes."
            />
            <div className="mx-auto mt-2 flex max-w-[560px] flex-wrap items-center justify-center gap-2">
              <span className="text-[12px] text-muted">Try</span>
              {EXAMPLE_QUERIES.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => selectExample(q)}
                  className="inline-flex h-8 items-center rounded-full border border-line bg-card px-3.5 text-[12.5px] font-medium text-ink transition-colors hover:border-[#CBCAC5] hover:bg-white"
                >
                  {q}
                </button>
              ))}
            </div>
            <div className="mx-auto mt-9 grid max-w-[620px] gap-2.5 sm:grid-cols-3">
              {[
                { icon: "search", title: "Hybrid retrieval", body: "Keywords catch exact terms; embeddings catch meaning." },
                { icon: "apps", title: "Every note type", body: "Transcript lines, formula cards and board notes in one list." },
                { icon: "my_location", title: "Jump back in", body: "Open any hit at the exact moment in the lecture notes." },
              ].map((f) => (
                <div key={f.title} className="rounded-[18px] border border-line bg-panel/50 p-3.5">
                  <Icon name={f.icon} size={17} className="text-ink" />
                  <p className="mt-2 text-[13px] font-medium text-ink">{f.title}</p>
                  <p className="mt-0.5 text-[12px] leading-relaxed text-muted">{f.body}</p>
                </div>
              ))}
            </div>
          </div>
        ) : null}

        {active && error ? (
          <ErrorState title="Search failed" message={error} onRetry={() => setNonce((n) => n + 1)} />
        ) : null}

        {active && !error && searching && !results ? (
          <div className="space-y-3">
            <Skeleton className="h-4 w-40" />
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="rounded-[20px] border border-line bg-panel/40 p-5">
                <Skeleton className="h-3.5 w-1/3" />
                <Skeleton className="mt-3 h-3.5 w-full" />
                <Skeleton className="mt-2 h-3.5 w-2/3" />
              </div>
            ))}
          </div>
        ) : null}

        {active && !error && results ? (
          <div className={cx("transition-opacity duration-150", searching && "opacity-60")}>
            <div className="mb-3.5 flex flex-wrap items-center justify-between gap-2 px-0.5">
              <p className="text-[12.5px] text-muted">
                <span className="font-medium text-ink">{results.total}</span> {results.total === 1 ? "result" : "results"} for{" "}
                <span className="font-medium text-ink">“{results.query}”</span>
                {course ? ` in ${course}` : ""}
                {type ? ` · ${kindLabel(type)} only` : ""}
              </p>
              <p className="font-mono text-[11.5px] text-muted">took {results.took_ms} ms</p>
            </div>

            {results.total === 0 ? (
              <EmptyState
                icon="search_off"
                title={`No matches for “${results.query}”`}
                body="Try different keywords, check the spelling, or loosen the filters. Archive searches transcripts, formulas and board notes together."
                action={
                  hasFilters ? (
                    <Button size="sm" pill icon="filter_alt_off" onClick={clearFilters}>
                      Clear filters
                    </Button>
                  ) : (
                    <Button size="sm" pill onClick={() => setQuery("")}>
                      Start a new search
                    </Button>
                  )
                }
              />
            ) : (
              <div className="space-y-2.5">
                {results.results.map((r) => (
                  <ResultCard key={r.chunk_id} result={r} query={results.query} onJump={() => jumpTo(r.timestamp_ms, r.lecture_id)} />
                ))}
              </div>
            )}
          </div>
        ) : null}
      </div>
    </div>
  );
}

function FilterControl({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block px-0.5 text-[11.5px] font-medium text-muted">{label}</span>
      {children}
    </label>
  );
}

function matchLabel(match: string): string {
  switch (match) {
    case "hybrid":
      return "Hybrid match";
    case "keyword":
      return "Keyword match";
    case "semantic":
      return "Meaning match";
    default:
      return match;
  }
}

function highlight(text: string, query: string): ReactNode[] {
  const tokens = Array.from(new Set(query.split(/\s+/).map((t) => t.trim()).filter((t) => t.length >= 2)))
    .sort((a, b) => b.length - a.length)
    .slice(0, 8)
    .map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (!tokens.length) return [text];
  let re: RegExp;
  try {
    re = new RegExp(`(${tokens.join("|")})`, "gi");
  } catch {
    return [text];
  }
  const parts = text.split(re);
  return parts.map((part, i) =>
    i % 2 === 1 ? (
      <mark key={i} className="rounded-[4px] bg-primary px-1 py-0 text-onprimary">
        {part}
      </mark>
    ) : (
      <span key={i}>{part}</span>
    ),
  );
}

function ResultCard({ result, query, onJump }: { result: SearchResult; query: string; onJump: () => void }) {
  return (
    <article className="rounded-[20px] border border-line bg-panel/45 p-4 transition-colors hover:bg-panel/75 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
        <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
          <h3 className="truncate text-[13.5px] font-medium tracking-[-0.01em] text-ink">{shortTitle(result.lecture_title)}</h3>
          <span className="text-[12px] text-muted">·</span>
          <span className="text-[12.5px] text-muted">{result.course}</span>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <span className="inline-flex items-center gap-1 rounded-full border border-line bg-card px-2.5 py-1 text-[11.5px] font-medium text-ink">
            <Icon name={kindIcon(result.kind)} size={13} />
            {kindLabel(result.kind)}
          </span>
          <span className="inline-flex items-center rounded-full bg-card px-2.5 py-1 text-[11.5px] text-muted">{matchLabel(result.match)}</span>
        </div>
      </div>

      <p className="mt-2.5 text-[14px] leading-[1.65] text-ink/85">{highlight(result.snippet, query)}</p>

      <div className="mt-3.5 flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          onClick={onJump}
          title="Open this moment in the notes"
          className="inline-flex h-8 items-center gap-1.5 rounded-full border border-line bg-card px-3 font-mono text-[12px] font-medium text-ink transition-colors hover:border-primary hover:bg-primary hover:text-onprimary"
        >
          <Icon name="schedule" size={14} />
          {result.timestamp}
        </button>
        <Button size="sm" pill variant="primary" icon="arrow_forward" onClick={onJump}>
          Open in notes
        </Button>
      </div>
    </article>
  );
}
