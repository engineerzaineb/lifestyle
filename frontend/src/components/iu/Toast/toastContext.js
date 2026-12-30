import { createContext, useContext } from "react";

// Contexte des messages (toasts)
export const ToastContext = createContext(null);

// Accès aux messages depuis un composant
export function useToastContext() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToastContext doit être utilisé dans ToastProvider");
  return ctx;
}
