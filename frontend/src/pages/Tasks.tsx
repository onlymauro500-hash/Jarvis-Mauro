import { useState, type FormEvent } from "react";
import { api, type Reminder, type Task, type User } from "../lib/api";
import { usePolling } from "../lib/usePolling";
import { formatWhen, isOverdue, localInputToIso } from "../lib/time";

const PRIORITY = { 1: "Baja", 2: "Normal", 3: "Alta", 4: "Urgente" } as Record<number, string>;

export function Tasks({ user }: { user: User }) {
  const [filter, setFilter] = useState<"open" | "done">("open");
  const tasks = usePolling(() => api.get<Task[]>(`/tasks?status=${filter}`), 20000);
  const reminders = usePolling(() => api.get<Reminder[]>("/reminders"), 20000);
  const [form, setForm] = useState({ title: "", due: "", priority: 2, category: "" });
  const [rem, setRem] = useState({ text: "", at: "" });
  const [error, setError] = useState<string | null>(null);
  const tz = user.timezone;

  const run = async (fn: () => Promise<unknown>) => {
    setError(null);
    try { await fn(); } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    await Promise.all([tasks.reload(), reminders.reload()]);
  };

  const addTask = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      await api.post("/tasks", {
        title: form.title.trim(), priority: form.priority, category: form.category.trim(),
        due_at: form.due ? localInputToIso(form.due) : null,
      });
      setForm({ title: "", due: "", priority: 2, category: "" });
    });
  };

  const addReminder = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      await api.post("/reminders", { text: rem.text.trim(), remind_at: localInputToIso(rem.at) });
      setRem({ text: "", at: "" });
    });
  };

  const list = tasks.data ?? [];

  return (
    <div className="page">
      <h1>Tareas y recordatorios</h1>
      {error && <p className="error-text" role="alert">{error}</p>}

      <div className="two-col">
        <section className="glass card">
          <h2>Nueva tarea</h2>
          <form className="stack" onSubmit={addTask}>
            <input aria-label="Título" required placeholder="¿Qué hay que hacer?" maxLength={500}
                   value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            <div className="row">
              <label>Fecha límite<input type="datetime-local" value={form.due} onChange={(e) => setForm({ ...form, due: e.target.value })} /></label>
              <label>Prioridad
                <select value={form.priority} onChange={(e) => setForm({ ...form, priority: Number(e.target.value) })}>
                  {[1, 2, 3, 4].map((p) => <option key={p} value={p}>{PRIORITY[p]}</option>)}
                </select>
              </label>
              <label>Categoría<input maxLength={60} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} /></label>
            </div>
            <button className="primary" disabled={!form.title.trim()}>Añadir tarea</button>
          </form>

          <div className="tabs" role="tablist">
            <button role="tab" aria-selected={filter === "open"} className={filter === "open" ? "on" : ""} onClick={() => setFilter("open")}>Pendientes</button>
            <button role="tab" aria-selected={filter === "done"} className={filter === "done" ? "on" : ""} onClick={() => setFilter("done")}>Completadas</button>
          </div>
          {tasks.data === null ? <div className="skeleton" /> : list.length === 0 ? (
            <p className="muted">{filter === "open" ? "No tienes tareas pendientes." : "Aún no has completado tareas."}</p>
          ) : (
            <ul className="task-list">
              {list.map((t) => (
                <li key={t.id} className={`p${t.priority} ${t.status === "open" && isOverdue(t.due_at) ? "overdue" : ""}`}>
                  <input type="checkbox" aria-label={`Completar ${t.title}`} checked={t.status === "done"}
                         onChange={() => void run(() => api.patch(`/tasks/${t.id}`, { status: t.status === "done" ? "open" : "done" }))} />
                  <div className="grow">
                    <div className={t.status === "done" ? "done-text" : ""}>{t.title}</div>
                    <div className="meta">
                      {t.due_at && <time>{formatWhen(t.due_at, tz)}</time>}
                      <span>{PRIORITY[t.priority]}</span>
                      {t.category && <span className="chip">{t.category}</span>}
                    </div>
                  </div>
                  <button className="ghost" aria-label={`Eliminar ${t.title}`}
                          onClick={() => { if (confirm(`¿Eliminar «${t.title}»?`)) void run(() => api.del(`/tasks/${t.id}`)); }}>✕</button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="glass card">
          <h2>Recordatorios</h2>
          <form className="stack" onSubmit={addReminder}>
            <input aria-label="Texto del recordatorio" required placeholder="Recuérdame…" maxLength={500}
                   value={rem.text} onChange={(e) => setRem({ ...rem, text: e.target.value })} />
            <label>Cuándo<input type="datetime-local" required value={rem.at} onChange={(e) => setRem({ ...rem, at: e.target.value })} /></label>
            <button className="primary" disabled={!rem.text.trim() || !rem.at}>Programar</button>
          </form>
          <p className="hint">JARVIS lo entrega aunque tengas la web cerrada: aparecerá en tus notificaciones. Las notificaciones push al móvil/Mac llegan en la Fase 10.</p>
          {reminders.data === null ? <div className="skeleton" /> : reminders.data.length === 0 ? (
            <p className="muted">Sin recordatorios programados.</p>
          ) : (
            <ul className="list">
              {reminders.data.map((r) => (
                <li key={r.id}>
                  <span>{r.text}</span>
                  <time>{formatWhen(r.remind_at, tz)}</time>
                  <button className="ghost" aria-label={`Cancelar ${r.text}`} onClick={() => void run(() => api.del(`/reminders/${r.id}`))}>✕</button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
