import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { App } from "./App";
import { coreStateFor } from "./pages/Home";
import type { Dashboard } from "./lib/api";

function mockFetch(routes: Record<string, unknown>) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const key = Object.keys(routes).find((k) => url.endsWith(k));
    if (!key) return new Response(JSON.stringify({ detail: "not found" }), { status: 404 });
    return new Response(JSON.stringify(routes[key]), { status: 200, headers: { "content-type": "application/json" } });
  }));
}

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const user = { id: "u1", email: "m@example.com", display_name: "Mauro", timezone: "Europe/Madrid", locale: "es" };
const dashboard: Dashboard = {
  user: { display_name: "Mauro", timezone: "Europe/Madrid" }, preferences: { theme_motion: "full" },
  tasks_due: [], open_task_count: 0, upcoming_reminders: [], active_jobs: [], notifications: [],
  unread_notifications: 0, integrations: { google_calendar: "not_connected" },
};

describe("App", () => {
  it("shows owner setup on a fresh install", async () => {
    mockFetch({ "/auth/status": { setup_required: true, setup_token_required: false, user: null } });
    render(<App />);
    expect(await screen.findByText("Configura JARVIS")).toBeTruthy();
  });

  it("shows login when not signed in", async () => {
    mockFetch({ "/auth/status": { setup_required: false, setup_token_required: false, user: null } });
    render(<App />);
    expect(await screen.findByText("Bienvenido")).toBeTruthy();
  });

  it("renders the dashboard with all eight sections and honest calendar state", async () => {
    mockFetch({ "/auth/status": { setup_required: false, setup_token_required: false, user }, "/dashboard": dashboard });
    render(<App />);
    expect(await screen.findByText(/Mauro\./)).toBeTruthy();
    for (const s of ["Home", "Assistant", "Calendar", "Tasks", "Research", "Memory", "History", "Settings"]) {
      expect(screen.getByRole("link", { name: s })).toBeTruthy();
    }
    await waitFor(() => expect(screen.getByText(/Google Calendar aún no está conectado/)).toBeTruthy());
  });

  it("shows the demo-mode notice on free hosting", async () => {
    mockFetch({ "/auth/status": { setup_required: false, setup_token_required: false, user, mode: "demo" }, "/dashboard": dashboard });
    render(<App />);
    expect(await screen.findByText(/Modo prueba/)).toBeTruthy();
  });

  it("reports a backend outage instead of a blank screen", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("network"); }));
    render(<App />);
    expect(await screen.findByText(/No se puede contactar/)).toBeTruthy();
  });
});

describe("core state", () => {
  it("reflects real system state", () => {
    expect(coreStateFor(null, null)).toBe("standby");
    expect(coreStateFor(null, "boom")).toBe("error");
    const job = { status: "running" } as Dashboard["active_jobs"][number];
    expect(coreStateFor({ ...dashboard, active_jobs: [job] }, null)).toBe("executing");
  });
});
