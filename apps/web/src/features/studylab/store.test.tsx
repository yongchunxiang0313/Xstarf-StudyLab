import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-router", () => ({
  useRouterState: (options?: {
    select?: (state: { location: { pathname: string } }) => unknown;
  }) =>
    options?.select
      ? options.select({ location: { pathname: "/" } })
      : { location: { pathname: "/" } },
  Link: ({ children }: { children?: unknown }) => children,
}));

import { LabProvider, useLab } from "./store";
import { STORAGE_KEY, demoData, emptyData } from "./model";

let lab: ReturnType<typeof useLab> | null = null;
function Probe() {
  lab = useLab();
  return <p>workspace ready</p>;
}
function renderLab() {
  return render(
    <LabProvider>
      <Probe />
    </LabProvider>,
  );
}
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const session = { user: { email: "a@example.com", displayName: "A" }, csrfToken: "csrf-1" };

describe("LabProvider (server edition)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
    lab = null;
  });

  it("asks the user to sign in and never falls back to browser data", async () => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(demoData()));
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url.endsWith("/auth/config")
          ? json(200, { registrationOpen: false })
          : json(401, { error: { code: "unauthorized", message: "Sign in to continue." } }),
      ),
    );
    renderLab();
    expect(await screen.findByText("Welcome back.")).toBeTruthy();
    expect(screen.queryByText("workspace ready")).toBeNull();
    expect(localStorage.getItem(STORAGE_KEY)).toBe(JSON.stringify(demoData()));
  });

  it("shows an explicit error when the server is unreachable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      }),
    );
    renderLab();
    expect(await screen.findByText("StudyLab is unavailable.")).toBeTruthy();
    expect(screen.queryByText("workspace ready")).toBeNull();
  });

  it("loads the account workspace and sends the CSRF token with changes", async () => {
    const workspace = { ...emptyData() };
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/auth/me")) return json(200, session);
      if (url.endsWith("/workspace")) return json(200, workspace);
      if (url.endsWith("/courses") && init?.method === "POST")
        return json(201, {
          id: "c1",
          name: "Algorithms",
          code: "",
          semester: "",
          description: "",
          demo: false,
        });
      return json(404, { error: { code: "not_found", message: "Not found" } });
    });
    vi.stubGlobal("fetch", fetchMock);
    renderLab();
    await waitFor(() => expect(lab?.ready).toBe(true));
    expect(lab?.user.email).toBe("a@example.com");
    await act(async () => {
      await lab?.actions.saveCourse({
        name: "Algorithms",
        code: "",
        semester: "",
        description: "",
      });
    });
    expect(lab?.data.courses.map((c) => c.name)).toEqual(["Algorithms"]);
    const [, init] = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/courses"))!;
    expect((init?.headers as Record<string, string>)["X-CSRF-Token"]).toBe("csrf-1");
    expect(init?.credentials).toBe("same-origin");
  });

  it("keeps local state unchanged when the server rejects a change", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.endsWith("/auth/me")) return json(200, session);
        if (url.endsWith("/workspace")) return json(200, emptyData());
        if (init?.method === "POST") return new Response("Bad gateway", { status: 502 });
        return json(404, {});
      }),
    );
    renderLab();
    await waitFor(() => expect(lab?.ready).toBe(true));
    await act(async () => {
      await lab?.actions.saveCourse({ name: "X", code: "", semester: "", description: "" });
    });
    expect(lab?.data.courses).toEqual([]);
    expect(lab?.saved).toBe(false);
  });
});
