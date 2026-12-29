import { useContext } from "react";
import { AuthContext } from "./authContextValue";

// Accès à la connexion depuis un composant
export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth doit être utilisé dans un AuthProvider");
  }
  return context;
}