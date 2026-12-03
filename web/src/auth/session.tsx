import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import { ApiError, onNotSignedIn } from "../api/client";
import { identity, type Me } from "../api/identity";

interface Session {
  /** undefined while we do not know yet. */
  user: Me | null | undefined;
  failed: ApiError | null;
  reload: () => void;
  signedIn: (user: Me) => void;
  signOut: () => Promise<void>;
}

const Context = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Me | null | undefined>(undefined);
  const [failed, setFailed] = useState<ApiError | null>(null);

  const reload = useCallback(() => {
    setFailed(null);
    identity.me().then(
      // A sign-in finished in the meantime wins over this older answer.
      (me) => setUser((current) => current ?? me),
      (error: ApiError) => {
        if (error.status === 401) setUser((current) => current ?? null);
        else setFailed(error);
      },
    );
  }, []);

  useEffect(() => {
    onNotSignedIn(() => setUser((current) => (current ? null : current)));
    reload();
  }, [reload]);

  const signOut = useCallback(async () => {
    await identity.signOut();
    setUser(null);
  }, []);

  return (
    <Context.Provider value={{ user, failed, reload, signedIn: setUser, signOut }}>{children}</Context.Provider>
  );
}

export function useSession(): Session {
  const context = useContext(Context);
  if (!context) throw new Error("useSession outside SessionProvider");
  return context;
}
