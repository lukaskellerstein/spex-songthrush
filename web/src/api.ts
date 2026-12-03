export class ApiError extends Error {
  constructor(public code: string, public params: Record<string, unknown> = {}, public status = 400) {
    super(code);
  }
}

export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(`/api/${path}`, {
    method,
    credentials: "same-origin",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(data.code ?? "unknown", data.params ?? {}, response.status);
  return data as T;
}
