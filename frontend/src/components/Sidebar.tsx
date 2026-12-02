import type { ReactNode } from "react";

export const SECTIONS = [
  { id: "home", label: "Home" },
  { id: "assistant", label: "Assistant" },
  { id: "calendar", label: "Calendar" },
  { id: "tasks", label: "Tasks" },
  { id: "research", label: "Research" },
  { id: "memory", label: "Memory" },
  { id: "history", label: "History" },
  { id: "settings", label: "Settings" },
] as const;

export type SectionId = (typeof SECTIONS)[number]["id"];

const ICONS: Record<SectionId, ReactNode> = {
  home: <path d="M4 11.5 12 5l8 6.5V20a1 1 0 0 1-1 1h-4.5v-6h-5v6H5a1 1 0 0 1-1-1z" />,
  assistant: <><circle cx="12" cy="12" r="3.2" /><circle cx="12" cy="12" r="7.5" strokeDasharray="3 2.4" /></>,
  calendar: <><rect x="4" y="5.5" width="16" height="14.5" rx="2" /><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4" /></>,
  tasks: <><path d="m5 7 1.6 1.6L9.5 5.7M5 13l1.6 1.6 2.9-2.9M5 19l1.6 1.6 2.9-2.9" /><path d="M12.5 7.5H20M12.5 13.5H20M12.5 19.5H20" /></>,
  research: <><circle cx="10.5" cy="10.5" r="6" /><path d="m15 15 5 5" /></>,
  memory: <><path d="M12 4.5a4 4 0 0 0-7 2.6A3.6 3.6 0 0 0 4 13.5a3.7 3.7 0 0 0 3 5.6A3.2 3.2 0 0 0 12 20zM12 4.5a4 4 0 0 1 7 2.6 3.6 3.6 0 0 1 1 6.4 3.7 3.7 0 0 1-3 5.6A3.2 3.2 0 0 1 12 20z" /></>,
  history: <><path d="M4.5 12a7.5 7.5 0 1 0 2.2-5.3L4.5 9" /><path d="M4.5 4.5V9H9M12 8v4.5l3 2" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M12 3.5v2.2M12 18.3v2.2M20.5 12h-2.2M5.7 12H3.5M18 6l-1.6 1.6M7.6 16.4 6 18M18 18l-1.6-1.6M7.6 7.6 6 6" /></>,
};

export function Icon({ id }: { id: SectionId }) {
  return (
    <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.6"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      {ICONS[id]}
    </svg>
  );
}

export function Sidebar({ active, onNavigate }: { active: SectionId; onNavigate: (id: SectionId) => void }) {
  return (
    <nav className="sidebar" aria-label="Secciones">
      <div className="brand" aria-hidden><span className="brand-dot" /> <span className="brand-name">JARVIS</span></div>
      <ul>
        {SECTIONS.map((s) => (
          <li key={s.id}>
            <a
              href={s.id === "home" ? "/" : `/${s.id}`}
              className={active === s.id ? "active" : ""}
              aria-current={active === s.id ? "page" : undefined}
              title={s.label}
              onClick={(e) => { e.preventDefault(); onNavigate(s.id); }}
            >
              <Icon id={s.id} />
              <span>{s.label}</span>
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}
