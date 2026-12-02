import { Icon, type SectionId } from "../components/Sidebar";

type PendingId = Extract<SectionId, "assistant" | "calendar" | "research" | "memory">;

const INFO: Record<PendingId, { title: string; phase: string; will: string[]; needs: string }> = {
  assistant: {
    title: "Asistente", phase: "Fases 4–6",
    will: ["Conversación por texto y voz con contexto", "Respuestas habladas con voz masculina natural",
      "Activación con «Hey Jarvis»", "Planificar y lanzar trabajos en la nube"],
    needs: "Una API key de un proveedor de IA y otra de voz, configuradas de forma segura en el servidor.",
  },
  calendar: {
    title: "Agenda", phase: "Fase 8",
    will: ["Consultar, crear, mover y cancelar eventos", "Detectar conflictos y huecos libres",
      "Confirmación antes de cambios importantes"],
    needs: "Un cliente OAuth gratuito de Google Cloud (te guiaré paso a paso).",
  },
  research: {
    title: "Investigación", phase: "Fase 11",
    will: ["Investigaciones autónomas en la nube durante horas", "Fuentes citadas; hechos, estimaciones e hipótesis separados",
      "Informes descargables e investigaciones programadas"],
    needs: "Proveedor de IA y de búsqueda web (coste por uso, con límite de gasto).",
  },
  memory: {
    title: "Memoria", phase: "Fase 9",
    will: ["Recordar proyectos, decisiones, preferencias y contactos", "Consultar, editar y borrar recuerdos",
      "Nada sensible se guarda sin tu permiso"],
    needs: "Nada externo; usa la base de datos de JARVIS.",
  },
};

export function Pending({ section }: { section: PendingId }) {
  const i = INFO[section];
  return (
    <div className="page">
      <h1>{i.title}</h1>
      <section className="glass card pending">
        <div className="pending-icon"><Icon id={section} /></div>
        <p className="eyebrow">En construcción · {i.phase}</p>
        <p>Este módulo todavía no está disponible. No hay funciones simuladas: aparecerá cuando esté terminado y probado.</p>
        <h3>Qué hará</h3>
        <ul>{i.will.map((w) => <li key={w}>{w}</li>)}</ul>
        <h3>Qué hace falta</h3>
        <p className="muted">{i.needs}</p>
      </section>
    </div>
  );
}
