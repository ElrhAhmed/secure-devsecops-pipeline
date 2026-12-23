import { useEffect, useRef, useState } from "react";
import { errorMessage, previewStarter } from "./api";
import { sameOptions } from "./starter";
import type { StarterSpec } from "./types";
import { firstView, nextView, type View } from "./workbench";

const TYPING_DELAY = 200;

/** Keeps a preview of the settings up to date. Null settings leave the last one in place. */
export function useStarterPreview(spec: StarterSpec | null, start: string) {
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const shown = useRef<StarterSpec | null>(null);
  const key = spec && JSON.stringify(spec);

  useEffect(() => {
    if (!key) return;
    const next = JSON.parse(key) as StarterSpec;
    const previous = shown.current;
    // A new name touches most files. Marking them all would say nothing.
    const onlyRenamed = previous !== null && sameOptions(previous, next);
    const request = new AbortController();
    const timer = setTimeout(
      async () => {
        setLoading(true);
        try {
          const files = await previewStarter(next, request.signal);
          shown.current = next;
          setView((current) => (current ? nextView(current, files, !onlyRenamed) : firstView(files, start)));
          setError(null);
        } catch (failure) {
          if (request.signal.aborted) return;
          setError(errorMessage(failure));
        }
        setLoading(false);
      },
      onlyRenamed ? TYPING_DELAY : 0,
    );
    return () => {
      clearTimeout(timer);
      request.abort();
    };
  }, [key, start, attempt]);

  return {
    view,
    error,
    loading,
    onRetry: () => setAttempt((count) => count + 1),
    onSelect: (selected: string) => setView((current) => current && { ...current, selected }),
  };
}
