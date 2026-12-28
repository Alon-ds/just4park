import { useCallback, useRef, useState } from "react";
import { useFocusEffect } from "expo-router";

export type LoadState<T> =
  | { status: "loading" }
  | { status: "ready"; data: T }
  | { status: "error" };

/** Loads when the screen comes into focus and on demand; a slow older response never overwrites a newer one. */
export function useLoad<T>(load: () => Promise<T>) {
  const [state, setState] = useState<LoadState<T>>({ status: "loading" });
  const [refreshing, setRefreshing] = useState(false);
  const attempt = useRef(0);
  const loadRef = useRef(load);
  loadRef.current = load;

  const reload = useCallback(async (showSpinner = false) => {
    const mine = ++attempt.current;
    if (showSpinner) setState({ status: "loading" });
    try {
      const data = await loadRef.current();
      if (attempt.current === mine) setState({ status: "ready", data });
    } catch {
      if (attempt.current === mine) setState((previous) => (previous.status === "ready" ? previous : { status: "error" }));
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      void reload();
      return () => { attempt.current += 1; };
    }, [reload]),
  );

  const refresh = useCallback(async () => {
    setRefreshing(true);
    await reload();
    setRefreshing(false);
  }, [reload]);

  return { state, reload, refresh, refreshing };
}
