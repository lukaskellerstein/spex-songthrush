import { api } from "./client";

export type Role = "parent" | "office" | "director" | "teacher";
export type StaffRole = "office" | "teacher";

export interface Me {
  id: string;
  role: Role;
  name: string;
  email: string;
  family_id: string | null;
  language: "cs" | "en" | null;
}

export interface Account {
  id: string;
  email: string;
  name: string;
  role: Role;
  active: boolean;
}

const post = <T>(path: string, body?: unknown) => api<T>(`/identity${path}`, { method: "POST", body });

export const identity = {
  me: () => api<Me>("/identity/me"),
  signInWithPassword: (email: string, password: string) => post<Me>("/signin/password", { email, password }),
  requestLink: (email: string) => post<void>("/signin/link-request", { email }),
  signInWithLink: (token: string) => post<Me>("/signin/link", { token }),
  signOut: () => post<void>("/signout"),
  accounts: () => api<Account[]>("/identity/accounts"),
  createAccount: (account: { email: string; name: string; role: StaffRole; password: string }) =>
    post<Account>("/accounts", account),
  setActive: (id: string, active: boolean) => post<Account>(`/accounts/${id}/${active ? "activate" : "deactivate"}`),
  setPassword: (id: string, password: string) => post<void>(`/accounts/${id}/password`, { password }),
  changeOwnPassword: (current: string, password: string) => post<void>("/me/password", { current, password }),
};
