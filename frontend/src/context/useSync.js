import { useContext } from "react";
import { SyncContext } from "./SyncContextValue";

// Accès à la synchronisation depuis un composant
export function useSync() {
  const context = useContext(SyncContext);
  if (!context) {
    throw new Error("useSync doit être utilisé dans un SyncProvider");
  }
  return context;
}
