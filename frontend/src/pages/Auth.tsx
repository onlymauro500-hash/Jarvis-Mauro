import { useState, type FormEvent } from "react";
import { api, ApiError, type AuthStatus } from "../lib/api";
import { Core } from "../components/Core";

export function AuthScreen({ status, onDone }: { status: AuthStatus; onDone: () => void }) {
  const setup = status.setup_required;
  const [form, setForm] = useState({ email: "", display_name: "", password: "", setup_token: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (setup) {
        await api.post("/auth/setup", {
          email: form.email, display_name: form.display_name, password: form.password,
          timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
          setup_token: form.setup_token || undefined,
        });
      } else {
        await api.post("/auth/login", { email: form.email, password: form.password });
      }
      onDone();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Error de conexión";
      setError(
        msg === "invalid email or password" ? "Email o contraseña incorrectos"
          : msg.startsWith("too many") ? "Demasiados intentos. Espera unos minutos."
          : msg === "invalid setup token" ? "Código de instalación incorrecto"
          : msg,
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth">
      <div className="backdrop" aria-hidden />
      <Core state={busy ? "thinking" : error ? "error" : "standby"} size={220} />
      <form className="glass auth-card" onSubmit={submit}>
        <h1>{setup ? "Configura JARVIS" : "Bienvenido"}</h1>
        <p className="muted">{setup ? "Crea la cuenta del propietario. Solo se puede hacer una vez." : "Inicia sesión para continuar."}</p>
        {setup && (
          <label>Tu nombre<input required value={form.display_name} onChange={set("display_name")} autoComplete="name" /></label>
        )}
        <label>Email<input required type="email" value={form.email} onChange={set("email")} autoComplete="email" /></label>
        <label>Contraseña
          <input required type="password" minLength={setup ? 10 : undefined} value={form.password}
                 onChange={set("password")} autoComplete={setup ? "new-password" : "current-password"} />
        </label>
        {setup && status.setup_token_required && (
          <label>Código de instalación<input required value={form.setup_token} onChange={set("setup_token")} /></label>
        )}
        {setup && <p className="hint">Mínimo 10 caracteres.</p>}
        {error && <p className="error-text" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{setup ? "Crear cuenta" : "Entrar"}</button>
      </form>
    </div>
  );
}
