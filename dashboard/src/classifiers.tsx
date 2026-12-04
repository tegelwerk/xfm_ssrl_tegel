import { ReactNode, createContext, useCallback, useContext, useEffect, useState } from "react";
import { classifiers, type StoredClassifier } from "./api";

type ClassifierState = {
  items: StoredClassifier[];
  active: StoredClassifier | null;
  refresh: () => Promise<void>;
  retrieve: (item: StoredClassifier) => void;
};

const ClassifierContext = createContext<ClassifierState | null>(null);

export function ClassifierProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<StoredClassifier[]>([]);
  const [active, setActive] = useState<StoredClassifier | null>(null);

  const refresh = useCallback(async () => {
    setItems(await classifiers());
  }, []);

  useEffect(() => {
    refresh().catch(() => setItems([]));
  }, []);

  return (
    <ClassifierContext.Provider value={{ items, active, refresh, retrieve: setActive }}>
      {children}
    </ClassifierContext.Provider>
  );
}

export function useClassifiers(): ClassifierState {
  const state = useContext(ClassifierContext);
  if (!state) throw new Error("Classifier views need ClassifierProvider");
  return state;
}
