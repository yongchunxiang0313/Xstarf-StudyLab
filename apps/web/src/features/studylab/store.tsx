import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
  type Dispatch,
  type SetStateAction,
} from "react";
import { toast } from "sonner";
import {
  STORAGE_KEY,
  UNREADABLE_KEY,
  demoData,
  emptyData,
  parseBackup,
  type LabData,
} from "./model";

type Store = {
  data: LabData;
  setData: Dispatch<SetStateAction<LabData>>;
  ready: boolean;
  saved: boolean;
};
const Context = createContext<Store | null>(null);
export function LabProvider({ children }: { children: ReactNode }) {
  const [data, setData] = useState<LabData>(emptyData);
  const [ready, setReady] = useState(false);
  const [saved, setSaved] = useState(true);
  const [dirty, setDirty] = useState(false);
  useEffect(() => {
    let raw: string | null = null;
    try {
      raw = localStorage.getItem(STORAGE_KEY);
      setData(raw ? parseBackup(raw) : demoData());
      if (!raw) setDirty(true);
    } catch {
      setSaved(false);
      // Later edits rewrite STORAGE_KEY, so keep the unreadable original under a separate key.
      try {
        if (raw !== null && localStorage.getItem(UNREADABLE_KEY) === null)
          localStorage.setItem(UNREADABLE_KEY, raw);
      } catch {
        // Storage itself is unavailable; nothing further can be preserved.
      }
      toast.error(
        "Saved data could not be read. It has not been overwritten; restore a backup in Settings.",
      );
    }
    setReady(true);
  }, []);
  useEffect(() => {
    if (!ready || !dirty) return;
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
      setSaved(true);
    } catch {
      setSaved(false);
      toast.error("Browser storage is unavailable or full. Export your data to keep a backup.");
    }
  }, [data, ready, dirty]);
  const update: Dispatch<SetStateAction<LabData>> = (next) => {
    setDirty(true);
    setData(next);
  };
  return (
    <Context.Provider value={{ data, setData: update, ready, saved }}>{children}</Context.Provider>
  );
}
export function useLab() {
  const value = useContext(Context);
  if (!value) throw new Error("StudyLab provider is missing.");
  return value;
}
