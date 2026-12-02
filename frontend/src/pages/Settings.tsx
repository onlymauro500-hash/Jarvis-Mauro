import { useEffect, useMemo, useState, type FormEvent } from "react";
import { api, type Settings } from "../lib/api";

const UPCOMING: { name: string; phase: string }[] = [
  { name: "Idioma de JARVIS (español / inglés)", phase: "Fase 4" },
  { name: "Proveedor de IA y modelo", phase: "Fase 4" },
  { name: "Voz, velocidad, volumen y micrófono", phase: "Fase 5" },
  { name: "Activación por voz «Hey Jarvis»", phase: "Fase 6" },
  { name: "Google Calendar", phase: "Fase 8" },
  { name: "Memoria y privacidad", phase: "Fase 9" },
  { name: "Briefing matinal y notificaciones push", phase: "Fase 10" },
  { name: "Permisos de acciones y automatizaciones", phase: "Fase 11–12" },
  { name: "Consumo y límites de gasto", phase: "Fase 4 en adelante" },
];

export function SettingsPage({ onSaved, onLogout }: { onSaved: () => void; onLogout: () => void }) {
  const [s, setS] = useState<Settings | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const zones = useMemo(() => {
    try { return (Intl as unknown as { supportedValuesOf(k: string): string[] }).supportedValuesOf("timeZone"); }
    catch { return []; }
  }, []);

  useEffect(() => { api.get<Settings>("/settings").then(setS).catch((e) => setError(String(e.message ?? e))); }, []);

  if (!s) return <div className="page"><h1>Ajustes</h1>{error ? <p className="error-text">{error}</p> : <div className="skeleton" />}</div>;

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setMsg(null);
    setError(null);
    try {
      setS(await api.put<Settings>("/settings", s));
      setMsg("Guardado");
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const tzOptions = zones.includes(s.timezone) ? zones : [s.timezone, ...zones];

  return (
    <div className="page">
      <h1>Ajustes</h1>
      <div className="two-col">
        <form className="glass card stack" onSubmit={save}>
          <h2>General</h2>
          <label>Tu nombre<input required maxLength={80} value={s.display_name} onChange={(e) => setS({ ...s, display_name: e.target.value })} /></label>
          <label>Zona horaria
            <select value={s.timezone} onChange={(e) => setS({ ...s, timezone: e.target.value })}>
              {tzOptions.map((z) => <option key={z} value={z}>{z}</option>)}
            </select>
          </label>
          <label>Animaciones
            <select value={s.theme_motion} onChange={(e) => setS({ ...s, theme_motion: e.target.value as Settings["theme_motion"] })}>
              <option value="full">Completas</option><option value="reduced">Reducidas</option>
            </select>
          </label>
          {error && <p className="error-text" role="alert">{error}</p>}
          {msg && <p className="ok-text" role="status">{msg}</p>}
          <div className="row"><button className="primary">Guardar</button><button type="button" onClick={onLogout}>Cerrar sesión</button></div>
        </form>

        <section className="glass card">
          <h2>Próximamente</h2>
          <p className="hint">Estos ajustes aparecerán cuando su módulo esté construido y probado. No se muestran controles que todavía no funcionen.</p>
          <ul className="list">
            {UPCOMING.map((u) => <li key={u.name}><span>{u.name}</span><span className="chip">{u.phase}</span></li>)}
          </ul>
        </section>
      </div>
    </div>
  );
}
