import { useCallback, useEffect, useMemo, useState } from "react";
import type { PeriodPreset, PeriodSelection } from "../types/metrics";

const STORAGE_KEY = "hr-insights-period-v2";

function readStored(): PeriodSelection {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return { mode: "preset", range: "6m" };
    const parsed = JSON.parse(raw) as PeriodSelection;
    if (parsed?.mode === "custom" && parsed.start && parsed.end) return parsed;
    if (parsed?.mode === "preset" && ["3m", "6m", "12m", "all"].includes(parsed.range)) {
      return parsed;
    }
  } catch {
    /* ignore */
  }
  return { mode: "preset", range: "6m" };
}

export function usePeriodRange(initial: PeriodPreset = "6m") {
  const [selection, setSelectionState] = useState<PeriodSelection>(() => {
    const stored = readStored();
    return stored.mode === "preset" && !sessionStorage.getItem(STORAGE_KEY)
      ? { mode: "preset", range: initial }
      : stored;
  });

  const setSelection = useCallback((next: PeriodSelection) => {
    setSelectionState(next);
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      /* ignore */
    }
  }, []);

  const setPreset = useCallback(
    (range: PeriodPreset) => setSelection({ mode: "preset", range }),
    [setSelection],
  );

  const setCustom = useCallback(
    (start: string, end: string) => setSelection({ mode: "custom", start, end }),
    [setSelection],
  );

  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key !== STORAGE_KEY || !event.newValue) return;
      try {
        const parsed = JSON.parse(event.newValue) as PeriodSelection;
        setSelectionState(parsed);
      } catch {
        /* ignore */
      }
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  /** Back-compat alias used by older page wiring. */
  const range = useMemo(
    () => (selection.mode === "preset" ? selection.range : "custom"),
    [selection],
  );

  return {
    selection,
    setSelection,
    setPreset,
    setCustom,
    range,
    setRange: setPreset,
  };
}
