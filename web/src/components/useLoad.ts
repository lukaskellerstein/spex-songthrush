import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../api/client";

/**
 * What `load` returns, again after `reload()`. `load` must keep its identity between
 * renders; when it changes, the old data is dropped and a late old answer ignored.
 */
export function useLoad<T>(load: () => Promise<T>) {
  const [state, setState] = useState<{ from: unknown; data: T | null; error: ApiError | null }>({
    from: load,
    data: null,
    error: null,
  });
  const latest = useRef(0);

  const reload = useCallback(async () => {
    const request = ++latest.current;
    try {
      const data = await load();
      if (request === latest.current) setState({ from: load, data, error: null });
    } catch (e) {
      if (request === latest.current)
        setState((old) => ({ from: load, data: old.from === load ? old.data : null, error: e as ApiError }));
    }
  }, [load]);

  useEffect(() => {
    reload();
  }, [reload]);

  const current = state.from === load;
  return { data: current ? state.data : null, error: current ? state.error : null, reload };
}
