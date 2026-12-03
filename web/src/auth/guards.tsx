import type { ReactNode } from "react";
import { Navigate } from "react-router";

import type { Role } from "../api/identity";
import { Pending } from "../components/Pending";
import { useSession } from "./session";

export const HOME: Record<Role, string> = {
  parent: "/family",
  teacher: "/teacher",
  office: "/office",
  director: "/director",
};

/** Show `children` to these roles; others go to their own area, strangers to sign-in. */
export function RequireRole({ roles, children }: { roles: Role[]; children: ReactNode }) {
  const { user } = useSession();
  if (user === undefined) return <Pending />;
  if (user === null) return <Navigate to="/signin" replace />;
  if (!roles.includes(user.role)) return <Navigate to={HOME[user.role]} replace />;
  return children;
}

export function Start() {
  const { user } = useSession();
  if (user === undefined) return <Pending />;
  return <Navigate to={user ? HOME[user.role] : "/signin"} replace />;
}
