import { useCallback, useEffect, useRef, useState } from "react";
import { savedLotsApi } from "../api/services";
import { he } from "../i18n/he";
import { toggleSavedId } from "./savedLots";

/** Which lots the signed-in driver has saved, with an optimistic toggle for the result cards. */
export function useSavedLotIds(enabled: boolean) {
  const [ids, setIds] = useState<ReadonlySet<string>>(() => new Set());
  const [busy, setBusy] = useState<ReadonlySet<string>>(() => new Set());
  const [problem, setProblem] = useState<string | null>(null);
  const idsRef = useRef(ids);
  const inFlight = useRef(new Set<string>());
  const changes = useRef(0);

  const apply = useCallback((next: ReadonlySet<string>) => {
    idsRef.current = next;
    setIds(next);
  }, []);

  useEffect(() => {
    if (!enabled) {
      apply(new Set());
      return;
    }
    let cancelled = false;
    const changesAtStart = changes.current;
    savedLotsApi
      .list()
      .then((list) => {
        // A bookmark was tapped while this loaded: keep the newer state.
        if (!cancelled && changes.current === changesAtStart) apply(new Set(list.map((lot) => lot.lot_id)));
      })
      .catch(() => {
        /* Without the list every lot looks unsaved; saving is idempotent, so that is safe. */
      });
    return () => {
      cancelled = true;
    };
  }, [enabled, apply]);

  const toggle = useCallback(
    async (lotId: string) => {
      changes.current += 1;
      setProblem(null);
      setBusy((previous) => new Set(previous).add(lotId));
      try {
        const result = await toggleSavedId(
          { save: savedLotsApi.save, remove: savedLotsApi.remove },
          { get: () => idsRef.current, set: apply, inFlight: inFlight.current },
          lotId,
        );
        if (result === "limit") setProblem(he.favorites.limit);
        else if (result === "failed") setProblem(idsRef.current.has(lotId) ? he.favorites.removeFailed : he.favorites.saveFailed);
        return result;
      } finally {
        setBusy((previous) => {
          const next = new Set(previous);
          next.delete(lotId);
          return next;
        });
      }
    },
    [apply],
  );

  return {
    isSaved: (lotId: string) => ids.has(lotId),
    isBusy: (lotId: string) => busy.has(lotId),
    toggle,
    problem,
  };
}
