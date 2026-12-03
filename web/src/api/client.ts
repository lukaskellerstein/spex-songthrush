/** The one way to call the API: adds the CSRF header and reads the error shape. */

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    readonly params: Record<string, unknown> = {},
  ) {
    super(code);
  }
}

let notSignedIn: () => void = () => {};

/** Called when the server says the session is gone. */
export function onNotSignedIn(listener: () => void): void {
  notSignedIn = listener;
}

/** `body` is sent as JSON; a `file` is sent as it is, with its bytes untouched. */
export async function api<T>(
  path: string,
  options: { method?: string; body?: unknown; file?: { data: Blob; type: string } } = {},
): Promise<T> {
  const headers: Record<string, string> = { "X-Requested-With": "songthrush" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.file) headers["Content-Type"] = options.file.type;

  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method: options.method ?? "GET",
      headers,
      credentials: "same-origin",
      body: options.file?.data ?? (options.body === undefined ? undefined : JSON.stringify(options.body)),
    });
  } catch {
    throw new ApiError(0, "network");
  }

  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const error = new ApiError(response.status, body?.code ?? "unknown", body?.params ?? {});
    if (error.code === "not_signed_in") notSignedIn();
    throw error;
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}
