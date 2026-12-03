import { describe, expect, it, vi } from "vitest";

import { api, ApiError } from "../api/client";
import { cs } from "../i18n/cs";
import { en } from "../i18n/en";
import { error, fakeApi } from "./server";

describe("API client", () => {
  it("adds the CSRF header and sends JSON", async () => {
    const calls = fakeApi(null, { "POST /identity/x": { body: { ok: true } } });
    await expect(api("/identity/x", { method: "POST", body: { a: 1 } })).resolves.toEqual({ ok: true });
    expect(calls[0].headers).toEqual({ "X-Requested-With": "songthrush", "Content-Type": "application/json" });
    expect(calls[0].body).toEqual({ a: 1 });
  });

  it("turns the error shape into an ApiError", async () => {
    fakeApi(null, { "GET /identity/x": error(422, "password_too_short", { min: 10 }) });
    await expect(api("/identity/x")).rejects.toMatchObject({
      status: 422,
      code: "password_too_short",
      params: { min: 10 },
    });
  });

  it("copes with no server and with a body that is not JSON", async () => {
    vi.stubGlobal("fetch", async () => {
      throw new TypeError("offline");
    });
    await expect(api("/x")).rejects.toMatchObject({ code: "network" });
    vi.stubGlobal("fetch", async () => new Response("<html>", { status: 502 }));
    await expect(api("/x")).rejects.toBeInstanceOf(ApiError);
    await expect(api("/x")).rejects.toMatchObject({ code: "unknown" });
  });
});

describe("dictionaries", () => {
  it("have the same keys and no empty text", () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(cs).sort());
    expect([...Object.values(cs), ...Object.values(en)].every((text) => text.length > 0)).toBe(true);
  });
});
