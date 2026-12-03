/** A pretend API behind `fetch`, and the whole app rendered at a path. */
import { render } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router";
import { vi } from "vitest";

import type { Account, Me, Role } from "../api/identity";
import { App } from "../App";

export function me(role: Role, language: "cs" | "en" | null = null): Me {
  return { id: `id-${role}`, role, name: `Name ${role}`, email: `${role}@x.test`, family_id: null, language };
}

export interface Call {
  method: string;
  path: string;
  body: any;
  headers: Record<string, string>;
}

type Answer = { status?: number; body?: unknown };

export function error(status: number, code: string, params: object = {}): Answer {
  return { status, body: { code, message: code, params } };
}

/** `routes` maps "METHOD /path" to an answer; `/identity/me` follows `user`. */
export function fakeApi(user: Me | null, routes: Record<string, Answer | (() => Answer)> = {}) {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const call = {
      method: init.method ?? "GET",
      path: url.replace(/^\/api/, ""),
      // A file is kept as it is sent.
      body: typeof init.body === "string" ? JSON.parse(init.body) : (init.body ?? undefined),
      headers: init.headers as Record<string, string>,
    };
    calls.push(call);
    const route = routes[`${call.method} ${call.path}`];
    let answer = typeof route === "function" ? route() : route;
    if (!answer && call.path === "/identity/me") answer = user ? { body: user } : error(401, "not_signed_in");
    if (!answer && call.path === "/identity/signout") answer = { status: 204 };
    if (!answer) answer = error(404, "not_found");
    const status = answer.status ?? 200;
    return new Response(status === 204 ? null : JSON.stringify(answer.body ?? {}), { status });
  });
  return calls;
}

export const accounts: Account[] = [
  { id: "a1", email: "teacher@x.test", name: "Petr Dvořák", role: "teacher", active: true },
];

function Where() {
  return <div data-testid="path">{useLocation().pathname}</div>;
}

export function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <Where />
    </MemoryRouter>,
  );
}
