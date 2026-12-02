import { useState } from "react";
import { api, type Activity, type Job, type User } from "../lib/api";
import { usePolling } from "../lib/usePolling";
import { formatWhen } from "../lib/time";

const JOB_STATUS: Record<Job["status"], string> = {
  queued: "En cola", running: "Ejecutando", succeeded: "Terminado", dead: "Fallido", cancelled: "Cancelado",
};

const ACTION_LABEL: Record<string, string> = {
  "account.created": "Cuenta creada", "auth.login": "Inicio de sesión", "task.created": "Tarea creada",
  "task.updated": "Tarea actualizada", "task.deleted": "Tarea eliminada", "reminder.created": "Recordatorio creado",
  "reminder.cancelled": "Recordatorio cancelado", "reminder.delivered": "Recordatorio entregado",
  "settings.updated": "Ajustes cambiados", "job.cancel": "Trabajo cancelado", "job.retry": "Trabajo reintentado",
};

function describe(a: Activity): string {
  const label = ACTION_LABEL[a.action] ?? a.action;
  const d = a.detail as Record<string, unknown>;
  const extra = (d.title ?? d.text) as string | undefined;
  return extra ? `${label}: ${extra}` : label;
}

export function History({ user }: { user: User }) {
  const jobs = usePolling(() => api.get<Job[]>("/jobs"), 5000);
  const activity = usePolling(() => api.get<Activity[]>("/activity"), 15000);
  const [open, setOpen] = useState<Job | null>(null);
  const tz = user.timezone;

  const showJob = async (id: string) => setOpen(await api.get<Job>(`/jobs/${id}`));
  const act = async (fn: () => Promise<unknown>) => { await fn(); await jobs.reload(); if (open) await showJob(open.id); };

  return (
    <div className="page">
      <h1>Historial</h1>
      <div className="two-col">
        <section className="glass card">
          <h2>Trabajos en la nube</h2>
          <p className="hint">Se ejecutan en el servidor aunque cierres el navegador. Si un trabajo falla, se reintenta solo.</p>
          {jobs.data === null ? <div className="skeleton" /> : jobs.data.length === 0 ? (
            <p className="muted">Todavía no se ha ejecutado ningún trabajo.</p>
          ) : (
            <ul className="job-list">
              {jobs.data.map((j) => (
                <li key={j.id}>
                  <button className="row-button" onClick={() => void showJob(j.id)}>
                    <span className={`status s-${j.status}`}>{j.retrying ? "Reintentando" : JOB_STATUS[j.status]}</span>
                    <span className="grow">{j.title || j.type}</span>
                    <time>{formatWhen(j.created_at, tz)}</time>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="glass card">
          {open ? (
            <>
              <h2>{open.title || open.type} <button className="link" onClick={() => setOpen(null)}>Cerrar</button></h2>
              <dl className="facts">
                <dt>ID</dt><dd className="mono">{open.id}</dd>
                <dt>Estado</dt><dd>{JOB_STATUS[open.status]}{open.cancel_requested && open.status === "running" ? " (cancelando…)" : ""}</dd>
                <dt>Progreso</dt><dd><progress max={1} value={open.progress} /> {Math.round(open.progress * 100)} %</dd>
                <dt>Intentos</dt><dd>{open.attempts} / {open.max_attempts}</dd>
                <dt>Inicio</dt><dd>{open.started_at ? formatWhen(open.started_at, tz) : "—"}</dd>
                <dt>Fin</dt><dd>{open.finished_at ? formatWhen(open.finished_at, tz) : "—"}</dd>
                {open.last_error && <><dt>Error</dt><dd className="error-text mono">{open.last_error.split("\n")[0]}</dd></>}
              </dl>
              <div className="row">
                {(open.status === "queued" || open.status === "running") && (
                  <button onClick={() => void act(() => api.post(`/jobs/${open.id}/cancel`))}>Cancelar</button>
                )}
                {(open.status === "dead" || open.status === "cancelled") && (
                  <button onClick={() => void act(() => api.post(`/jobs/${open.id}/retry`))}>Reintentar</button>
                )}
              </div>
              <h3>Registro</h3>
              <ol className="events">
                {open.events?.map((e, i) => (
                  <li key={i} className={`lvl-${e.level}`}><time>{formatWhen(e.at, tz)}</time> {e.message}</li>
                ))}
              </ol>
            </>
          ) : (
            <>
              <h2>Actividad</h2>
              {activity.data === null ? <div className="skeleton" /> : (
                <ul className="list">
                  {activity.data.map((a) => (
                    <li key={a.id}>
                      <span><span className={`actor a-${a.actor}`}>{a.actor === "jarvis" ? "JARVIS" : a.actor === "user" ? "Tú" : "Sistema"}</span> {describe(a)}</span>
                      <time>{formatWhen(a.at, tz)}</time>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  );
}
