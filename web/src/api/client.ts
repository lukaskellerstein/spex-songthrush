export type Service = "identity" | "school" | "billing" | "messages";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    public details: Record<string, unknown> = {},
  ) {
    super(code);
  }
}

export async function api<T = unknown>(
  service: Service,
  path: string,
  options: { method?: string; body?: unknown; file?: File } = {},
): Promise<T> {
  const headers: Record<string, string> = { "X-Requested-With": "songthrush" };
  let body: BodyInit | undefined;
  if (options.file) {
    const form = new FormData();
    form.append("file", options.file);
    body = form;
  } else if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }
  const response = await fetch(`/api/${service}${path}`, {
    method: options.method ?? (body ? "POST" : "GET"),
    headers,
    body,
    credentials: "same-origin",
  });
  const text = await response.text();
  const data = text && response.headers.get("content-type")?.includes("json") ? JSON.parse(text) : text;
  if (!response.ok) {
    throw new ApiError(response.status, data?.code ?? "unknown", data?.details ?? {});
  }
  return data as T;
}
