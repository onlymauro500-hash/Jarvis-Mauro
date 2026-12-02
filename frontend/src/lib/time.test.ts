import { describe, expect, it } from "vitest";
import { formatWhen, greeting, isOverdue, localInputToIso } from "./time";

describe("time helpers", () => {
  it("greets by the user's timezone, not the browser's", () => {
    const at = new Date("2026-12-02T07:30:00Z"); // 08:30 Madrid, 02:30 New York
    expect(greeting("Europe/Madrid", at)).toBe("Buenos días");
    expect(greeting("America/New_York", at)).toBe("Buenas noches");
    expect(greeting("Europe/Madrid", new Date("2026-12-02T15:00:00Z"))).toBe("Buenas tardes");
  });

  it("labels today and tomorrow", () => {
    const now = new Date("2026-12-02T10:00:00Z");
    expect(formatWhen("2026-12-02T17:00:00Z", "Europe/Madrid", now)).toBe("Hoy, 18:00");
    expect(formatWhen("2026-12-03T08:00:00Z", "Europe/Madrid", now)).toBe("Mañana, 09:00");
    expect(formatWhen("2026-12-10T08:00:00Z", "Europe/Madrid", now)).toMatch(/09:00$/);
  });

  it("detects overdue and converts local input to ISO", () => {
    expect(isOverdue("2000-01-01T00:00:00Z")).toBe(true);
    expect(isOverdue(null)).toBe(false);
    expect(localInputToIso("2026-12-02T10:00")).toMatch(/^2026-12-0[12]T\d\d:00:00\.000Z$/);
  });
});
