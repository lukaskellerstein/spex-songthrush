export type Role = "director" | "office" | "teacher" | "parent";
export interface Account {
  id: string;
  email: string;
  name: string;
  role: Role;
  active: boolean;
  language?: "cs" | "en";
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
  ) {
    super(code);
  }
}

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/api/${path}`, {
    method,
    credentials: "same-origin",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const detail = await response.json().then((d) => d.detail, () => null);
    throw new ApiError(response.status, typeof detail === "string" ? detail : "unknown");
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}
