import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../../context/useAuth";

// Route protégée : connexion et rôle requis
export default function ProtectedRoute({ children, roles, requireOrganisateur }) {
  const { user, isAuthenticated, isLoaded } = useAuth();
  const location = useLocation();

  if (!isLoaded) return null;

  if (!isAuthenticated) {
    // On garde aussi les paramètres (ex. ?session_id= au retour d'un paiement)
    return <Navigate to="/login" state={{ from: location.pathname + location.search }} replace />;
  }

  if (requireOrganisateur && !user.is_organisateur && user.role !== "admin") {
    return <Navigate to="/home" replace />;
  }

  if (roles && !roles.includes(user.role)) {
    return <Navigate to="/" replace />;
  }

  return children;
}