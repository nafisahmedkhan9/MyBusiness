export type Business = {
  id: string;
  business_name: string;
  status: string;
  fallback_message: string | null;
};
export type Me = {
  name: string;
  email: string;
  must_verify_email: boolean;
  businesses: Business[];
};
export type Account = {
  id: string;
  phone_number_id: string;
  display_phone_number: string | null;
  connection_status: string;
};
export type RuleInput = {
  phone_number_id: string;
  trigger_type: "exact_match" | "contains";
  trigger_value: string;
  response_message: string;
  is_active: boolean;
};
export type Rule = RuleInput & { id: string };
export type Message = {
  id: string;
  customer_wa_id: string;
  direction: "inbound" | "outbound";
  message_type: string;
  message_text: string | null;
  status: string;
  error: string | null;
  created_at: string;
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection and try again.");
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (response.ok) return data as T;
  const detail = data?.detail;
  let message = "The server isn't responding properly. Check that the backend is running.";
  if (typeof detail === "string") message = detail;
  else if (Array.isArray(detail))
    message = detail.map((d) => `${String(d.loc.at(-1)).replaceAll("_", " ")}: ${d.msg}`).join(". ");
  // An expired session anywhere returns the app to the login screen.
  if (response.status === 401 && path !== "/auth/login" && path !== "/me")
    window.dispatchEvent(new Event("signed-out"));
  throw new ApiError(response.status, message);
}

export const errorText = (error: unknown) =>
  error instanceof Error ? error.message : "Something went wrong.";
