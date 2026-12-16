import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { savedLots, type SavedLot } from "@/api/client";
import { useAuth } from "@/auth/AuthProvider";
import { isSavedId, toggleSaved, type SavedLotInput, type ToggleResult } from "./toggle";

type Status = "idle" | "loading" | "ready" | "error";

interface SavedState {
  items: SavedLot[];
  status: Status;
  isSaved: (lotId: string) => boolean;
  isBusy: (lotId: string) => boolean;
  toggle: (lot: SavedLotInput) => Promise<ToggleResult>;
  reload: () => Promise<void>;
}

const SavedContext = createContext<SavedState | null>(null);

export function SavedLotsProvider({ children }: { children: React.ReactNode }) {
  const { user } = useAuth();
  const [items, setItems] = useState<SavedLot[]>([]);
  const [status, setStatus] = useState<Status>("idle");
  const [busy, setBusy] = useState<ReadonlySet<string>>(new Set());
  const itemsRef = useRef(items);
  const inFlight = useRef(new Set<string>());
  const changes = useRef(0);
  const loadAttempt = useRef(0);

  const apply = useCallback((next: SavedLot[]) => {
    itemsRef.current = next;
    setItems(next);
  }, []);

  const reload = useCallback(async () => {
    const attempt = ++loadAttempt.current;
    const changesAtStart = changes.current;
    setStatus((previous) => (previous === "ready" ? previous : "loading"));
    try {
      const list = await savedLots.list();
      if (attempt !== loadAttempt.current) return;
      // A bookmark was tapped while this was loading: the list is already out of date, so ask again.
      if (changes.current !== changesAtStart) return void reload();
      apply(list);
      setStatus("ready");
    } catch {
      if (attempt === loadAttempt.current) setStatus((previous) => (previous === "ready" ? previous : "error"));
    }
  }, [apply]);

  useEffect(() => {
    if (user) {
      void reload();
    } else {
      loadAttempt.current += 1;
      apply([]);
      setStatus("idle");
    }
  }, [user?.id, reload, apply]);

  const toggle = useCallback(
    async (lot: SavedLotInput) => {
      changes.current += 1;
      setBusy((previous) => new Set(previous).add(lot.lotId));
      try {
        return await toggleSaved(savedLots, { get: () => itemsRef.current, set: apply, inFlight: inFlight.current }, lot);
      } finally {
        setBusy((previous) => {
          const next = new Set(previous);
          next.delete(lot.lotId);
          return next;
        });
      }
    },
    [apply],
  );

  const value = useMemo<SavedState>(
    () => ({ items, status, isSaved: (id) => isSavedId(items, id), isBusy: (id) => busy.has(id), toggle, reload }),
    [items, status, busy, toggle, reload],
  );
  return <SavedContext.Provider value={value}>{children}</SavedContext.Provider>;
}

export function useSavedLots(): SavedState {
  const value = useContext(SavedContext);
  if (!value) throw new Error("useSavedLots must be used inside SavedLotsProvider");
  return value;
}
