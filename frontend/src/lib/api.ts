// Thin client for JARVIS Core. Session lives in an httpOnly cookie; mutations send the CSRF token.

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

function csrfToken(): string {
  const m = document.cookie.match(/(?:^|;\s*)jarvis_csrf=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["content-type"] = "application/json";
  if (method !== "GET") headers["x-csrf-token"] = csrfToken();
  const res = await fetch(`/api/v1${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const data = await res.json();
      msg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      /* non-JSON error */
    }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  get: <T>(p: string) => request<T>("GET", p),
  post: <T>(p: string, b?: unknown) => request<T>("POST", p, b ?? {}),
  patch: <T>(p: string, b: unknown) => request<T>("PATCH", p, b),
  put: <T>(p: string, b: unknown) => request<T>("PUT", p, b),
  del: <T>(p: string) => request<T>("DELETE", p),
};

// ---- types mirrored from the backend ----
export interface User { id: string; email: string; display_name: string; timezone: string; locale: string }
export interface AuthStatus { setup_required: boolean; setup_token_required: boolean; user: User | null; mode?: "demo" | "standard" }
export interface Task {
  id: number; title: string; notes: string; status: "open" | "done" | "cancelled"; priority: number;
  category: string; due_at: string | null; completed_at: string | null; created_at: string;
}
export interface Reminder {
  id: number; text: string; remind_at: string; status: "scheduled" | "queued" | "delivered" | "cancelled";
  task_id: number | null; delivered_at: string | null;
}
export interface Job {
  id: string; type: string; title: string; status: "queued" | "running" | "succeeded" | "dead" | "cancelled";
  progress: number; progress_message: string; attempts: number; max_attempts: number; created_at: string;
  started_at: string | null; finished_at: string | null; last_error: string | null; retrying: boolean;
  cancel_requested: boolean; events?: { at: string; level: string; message: string }[];
}
export interface Notification { id: number; kind: string; title: string; body: string; created_at: string; read_at: string | null }
export interface Activity { id: number; at: string; actor: string; action: string; detail: Record<string, unknown> }
export interface Settings { display_name: string; timezone: string; theme_motion: "full" | "reduced" }
export interface Dashboard {
  user: { display_name: string; timezone: string };
  preferences: { theme_motion: "full" | "reduced" };
  tasks_due: Task[]; open_task_count: number; upcoming_reminders: Reminder[]; active_jobs: Job[];
  notifications: Notification[]; unread_notifications: number;
  integrations: Record<string, string>;
}
