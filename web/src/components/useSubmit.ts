import { useState, type FormEvent } from "react";

import { ApiError } from "../api/client";

/** One action at a time, with the server's refusal kept for <ErrorMessage>. */
export function useSubmit() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [done, setDone] = useState(false);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    setDone(false);
    try {
      await action();
      setDone(true);
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(false);
    }
  }

  const onSubmit = (action: () => Promise<unknown>) => (event: FormEvent) => {
    event.preventDefault();
    run(action);
  };

  /** Forget the last result, because the form has changed since. */
  const touched = () => {
    setDone(false);
    setError(null);
  };

  return { busy, error, done, run, onSubmit, touched };
}
