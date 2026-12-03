"use client";

import { useEffect, useState } from "react";

const POLL_MS = 3000;

/**
 * Load data and keep polling while `isBusy(data)` is true.
 * `load` and `isBusy` must be stable (module-level) functions.
 */
export function useResource<T>(
  load: (arg: string) => Promise<T>,
  arg: string,
  isBusy: (data: T) => boolean,
) {
  const [state, setState] = useState<{ arg: string; data?: T; error?: Error }>({ arg });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let busy = false;

    async function tick() {
      try {
        const data = await load(arg);
        if (stopped) return;
        busy = isBusy(data);
        setState({ arg, data });
      } catch (error) {
        if (stopped) return;
        setState((old) => ({ arg, data: old.arg === arg ? old.data : undefined, error: error as Error }));
      }
      if (busy) timer = setTimeout(tick, POLL_MS);
    }

    tick();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [load, arg, isBusy, version]);

  const current = state.arg === arg ? state : { arg, data: undefined, error: undefined };
  return { data: current.data, error: current.error, reload: () => setVersion((v) => v + 1) };
}
