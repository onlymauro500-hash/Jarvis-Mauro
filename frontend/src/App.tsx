import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type AuthStatus, type User } from "./lib/api";
import { Sidebar, SECTIONS, type SectionId } from "./components/Sidebar";
import { AuthScreen } from "./pages/Auth";
import { Home } from "./pages/Home";
import { Tasks } from "./pages/Tasks";
import { History } from "./pages/History";
import { SettingsPage } from "./pages/Settings";
import { Pending } from "./pages/Pending";

function sectionFromPath(path: string): SectionId {
  const id = path.replace(/^\//, "").split("/")[0] || "home";
  return (SECTIONS.find((s) => s.id === id)?.id ?? "home") as SectionId;
}

export function App() {
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [section, setSection] = useState<SectionId>(() => sectionFromPath(location.pathname));

  const refreshAuth = useCallback(async () => {
    try {
      setStatus(await api.get<AuthStatus>("/auth/status"));
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "No se puede contactar con JARVIS Core");
    }
  }, []);

  useEffect(() => { void refreshAuth(); }, [refreshAuth]);
  useEffect(() => {
    const onPop = () => setSection(sectionFromPath(location.pathname));
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = (id: SectionId) => {
    history.pushState(null, "", id === "home" ? "/" : `/${id}`);
    setSection(id);
  };

  if (error) return <div className="boot"><p className="error-text">{error}</p><button onClick={refreshAuth}>Reintentar</button></div>;
  if (!status) return <div className="boot"><div className="boot-dot" /></div>;
  if (!status.user) return <AuthScreen status={status} onDone={refreshAuth} />;

  const user: User = status.user;
  const logout = async () => { await api.post("/auth/logout"); await refreshAuth(); };

  return (
    <div className="shell">
      <div className="backdrop" aria-hidden />
      <Sidebar active={section} onNavigate={navigate} />
      <main className="content" key={section}>
        {status.mode === "demo" && (
          <p className="demo-banner" role="note">
            Modo prueba (alojamiento gratuito): el servidor se duerme si nadie lo usa y tarda ~1 minuto en despertar.
            Los recordatorios no se pierden, pero pueden llegar con retraso.
          </p>
        )}
        {section === "home" && <Home user={user} onNavigate={navigate} />}
        {section === "tasks" && <Tasks user={user} />}
        {section === "history" && <History user={user} />}
        {section === "settings" && <SettingsPage onSaved={refreshAuth} onLogout={logout} />}
        {(section === "assistant" || section === "calendar" || section === "research" || section === "memory") && (
          <Pending section={section} />
        )}
      </main>
    </div>
  );
}
