import { useState } from "react";
import { AuthContext } from "./authContextValue";
import { STORAGE_KEYS } from "../utils/constants";

// Connexion : utilisateur et jetons JWT gardés dans le navigateur
// Session gardée dans le navigateur (lue une seule fois, au démarrage)
function lireSession() {
  try {
    const storedUser = localStorage.getItem(STORAGE_KEYS.USER);
    const storedToken = localStorage.getItem(STORAGE_KEYS.TOKEN);
    if (storedUser && storedToken) {
      return {
        user: JSON.parse(storedUser),
        token: storedToken,
        refresh: localStorage.getItem(STORAGE_KEYS.REFRESH_TOKEN),
      };
    }
  } catch (err) {
    console.error("Erreur chargement auth :", err);
  }
  return { user: null, token: null, refresh: null };
}

export function AuthProvider({ children }) {
  const [session] = useState(lireSession);
  const [user, setUser] = useState(session.user);
  const [token, setToken] = useState(session.token);
  const [refreshToken, setRefreshToken] = useState(session.refresh);
  const isLoaded = true;

  const login = (userData, accessToken, refreshTokenValue = null) => {
    localStorage.setItem(STORAGE_KEYS.USER, JSON.stringify(userData));
    localStorage.setItem(STORAGE_KEYS.TOKEN, accessToken);
    if (refreshTokenValue) {
      localStorage.setItem(STORAGE_KEYS.REFRESH_TOKEN, refreshTokenValue);
    }

    setUser(userData);
    setToken(accessToken);
    if (refreshTokenValue) {
      setRefreshToken(refreshTokenValue);
    }
  };

  const logout = () => {
    setUser(null);
    setToken(null);
    setRefreshToken(null);
    localStorage.removeItem(STORAGE_KEYS.USER);
    localStorage.removeItem(STORAGE_KEYS.TOKEN);
    localStorage.removeItem(STORAGE_KEYS.REFRESH_TOKEN);
  };

  const updateUser = (newUserData) => {
    const merged = { ...user, ...newUserData };
    setUser(merged);
    localStorage.setItem(STORAGE_KEYS.USER, JSON.stringify(merged));
  };

  const value = {
    user,
    token,
    refreshToken,
    isAuthenticated: !!user && !!token,
    isLoaded,
    login,
    logout,
    updateUser,
  };

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}