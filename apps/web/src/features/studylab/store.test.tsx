import { act, render, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { LabProvider, useLab } from "./store";
import { STORAGE_KEY, UNREADABLE_KEY, uid } from "./model";

let api: ReturnType<typeof useLab> | null = null;
function Probe() {
  api = useLab();
  return null;
}

describe("LabProvider persistence", () => {
  afterEach(() => {
    localStorage.clear();
    api = null;
  });

  it("keeps unreadable saved data recoverable after the user edits the workspace", async () => {
    localStorage.setItem(STORAGE_KEY, '{"version":1,"courses":"corrupt"}');
    render(
      <LabProvider>
        <Probe />
      </LabProvider>,
    );
    await waitFor(() => expect(api?.ready).toBe(true));
    expect(api?.saved).toBe(false);
    act(() => {
      api?.setData((d) => ({
        ...d,
        courses: [{ id: uid(), name: "New", code: "", semester: "", description: "", demo: false }],
      }));
    });
    await waitFor(() => expect(api?.saved).toBe(true));
    expect(localStorage.getItem(UNREADABLE_KEY)).toBe('{"version":1,"courses":"corrupt"}');
  });

  it("seeds the illustrative demonstration course for a new browser", async () => {
    render(
      <LabProvider>
        <Probe />
      </LabProvider>,
    );
    await waitFor(() => expect(localStorage.getItem(STORAGE_KEY)).not.toBeNull());
    expect(api?.data.courses[0]?.demo).toBe(true);
    expect(localStorage.getItem(UNREADABLE_KEY)).toBeNull();
  });
});
