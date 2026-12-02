import { useEffect, useState, type FormEvent } from "react";
import { api, type Dashboard, type User } from "../lib/api";
import { usePolling } from "../lib/usePolling";
import { formatClock, formatLongDate, formatWhen, greeting, isOverdue } from "../lib/time";
import { Core, type CoreState } from "../components/Core";
import type { SectionId } from "../components/Sidebar";

export function coreStateFor(d: Dashboard | null, loadError: string | null): CoreState {
  if (loadError) return "error";
  if (d && d.active_jobs.some((j) => j.status === "running" || j.status === "queued")) return "executing";
  return "standby";
}

function useNow(ms = 1000) {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => { const id = setInterval(() => setNow(new Date()), ms); return () => clearInterval(id); }, [ms]);
  return now;
}

export function Home({ user, onNavigate }: { user: User; onNavigate: (s: SectionId) => void }) {
  const { data, error, reload } = usePolling(() => api.get<Dashboard>("/dashboard"), 15000);
  const now = useNow();
  const tz = user.timezone;
  const [quick, setQuick] = useState("");
  const [saving, setSaving] = useState(false);
  const reduced = data?.preferences.theme_motion === "reduced"
    || (typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);

  const addQuick = async (e: FormEvent) => {
    e.preventDefault();
    if (!quick.trim()) return;
    setSaving(true);
    try {
      await api.post("/tasks", { title: quick.trim() });
      setQuick("");
      await reload();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="home">
      <header className="home-head">
        <div>
          <p className="eyebrow">{formatLongDate(tz, now)}</p>
          <h1 className="greeting">{greeting(tz, now)}, {user.display_name}.</h1>
        </div>
        <div className="clock" aria-label="Hora actual">{formatClock(tz, now)}</div>
      </header>

      <section className="home-grid">
        <div className="core-wrap">
          <Core state={coreStateFor(data, error)} reducedMotion={reduced} />
          <form className="quick glass" onSubmit={addQuick}>
            <input
              aria-label="Añadir tarea rápida"
              placeholder="Apunta algo… (p. ej. revisar el presupuesto)"
              value={quick}
              onChange={(e) => setQuick(e.target.value)}
              maxLength={500}
            />
            <button className="primary" disabled={saving || !quick.trim()}>Añadir</button>
          </form>
          <p className="hint center">La conversación por voz y texto llega en las fases 4 y 5.</p>
        </div>

        <div className="cards">
          <article className="glass card">
            <h2>Agenda de hoy</h2>
            {data?.integrations.google_calendar === "not_connected" ? (
              <p className="muted">Google Calendar aún no está conectado (Fase 8).</p>
            ) : null}
          </article>

          <article className="glass card">
            <h2>Tareas para hoy <button className="link" onClick={() => onNavigate("tasks")}>Ver todas ({data?.open_task_count ?? 0})</button></h2>
            {!data ? <Skeleton /> : data.tasks_due.length === 0 ? (
              <p className="muted">Nada vence hoy.</p>
            ) : (
              <ul className="list">
                {data.tasks_due.map((t) => (
                  <li key={t.id} className={isOverdue(t.due_at, now) ? "overdue" : ""}>
                    <span>{t.title}</span>
                    <time>{t.due_at && formatWhen(t.due_at, tz, now)}</time>
                  </li>
                ))}
              </ul>
            )}
          </article>

          <article className="glass card">
            <h2>Próximos recordatorios</h2>
            {!data ? <Skeleton /> : data.upcoming_reminders.length === 0 ? (
              <p className="muted">Sin recordatorios programados.</p>
            ) : (
              <ul className="list">
                {data.upcoming_reminders.map((r) => (
                  <li key={r.id}><span>{r.text}</span><time>{formatWhen(r.remind_at, tz, now)}</time></li>
                ))}
              </ul>
            )}
          </article>

          <article className="glass card">
            <h2>Trabajos en curso <button className="link" onClick={() => onNavigate("history")}>Historial</button></h2>
            {!data ? <Skeleton /> : data.active_jobs.length === 0 ? (
              <p className="muted">No hay trabajos en ejecución.</p>
            ) : (
              <ul className="list">
                {data.active_jobs.map((j) => (
                  <li key={j.id}>
                    <span>{j.title || j.type}</span>
                    <progress max={1} value={j.progress} aria-label="Progreso" />
                  </li>
                ))}
              </ul>
            )}
          </article>

          <article className="glass card">
            <h2>Notificaciones {data && data.unread_notifications > 0 && <span className="badge">{data.unread_notifications}</span>}
              {data && data.unread_notifications > 0 && (
                <button className="link" onClick={async () => { await api.post("/notifications/read-all"); await reload(); }}>
                  Marcar leídas
                </button>
              )}
            </h2>
            {!data ? <Skeleton /> : data.notifications.length === 0 ? (
              <p className="muted">Sin notificaciones.</p>
            ) : (
              <ul className="list">
                {data.notifications.map((n) => (
                  <li key={n.id} className={n.read_at ? "" : "unread"}>
                    <span>{n.title}</span><time>{formatWhen(n.created_at, tz, now)}</time>
                  </li>
                ))}
              </ul>
            )}
          </article>
        </div>
      </section>
      {error && <p className="error-text" role="alert">No se pudo actualizar el panel: {error}</p>}
    </div>
  );
}

function Skeleton() {
  return <div className="skeleton" aria-busy="true" />;
}
