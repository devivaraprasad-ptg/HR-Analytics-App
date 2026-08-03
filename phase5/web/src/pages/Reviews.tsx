import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import { EmptyTier2 } from "../components/EmptyTier2";
import { RankedTable } from "../components/RankedTable";
import type { ReviewSearchResponse } from "../types/metrics";

export function ReviewsPage() {
  const [available, setAvailable] = useState(false);
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<ReviewSearchResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api
      .reviewStatus()
      .then((status) => setAvailable(status.available))
      .catch((err: Error) => setError(err.message));
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const response = await api.searchReviews(query);
      setResult(response);
      setAvailable(response.available);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <h1 className="page-title">Reviews</h1>
      {error ? <div className="error">{error}</div> : null}
      {!available ? (
        <EmptyTier2 title="Unavailable" message="Review search is not available in this environment." />
      ) : null}
      <form className="ask-form" onSubmit={onSubmit}>
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search reviews…"
          disabled={!available}
        />
        <button type="submit" disabled={!available || loading}>
          {loading ? "Searching…" : "Search"}
        </button>
      </form>
      {result?.reason ? <div className="banner">{result.reason}</div> : null}
      <section className="panel">
        <h2>Results</h2>
        <RankedTable
          columns={[
            { key: "review_id", label: "Review" },
            { key: "overall_rating", label: "Rating" },
            { key: "score", label: "Score" },
            { key: "review_text", label: "Snippet" },
          ]}
          rows={(result?.results as Array<Record<string, unknown>>) ?? []}
          emptyMessage="No matches."
        />
      </section>
    </div>
  );
}
