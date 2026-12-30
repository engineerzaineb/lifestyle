import axios from "axios";
import { API_BASE_URL, STORAGE_KEYS } from "../utils/constants";

// Client HTTP qui appelle le serveur Django
const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
    Accept: "application/json",
  },
  timeout: 15000,
});

// Ajoute le jeton JWT à chaque requête
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem(STORAGE_KEYS.TOKEN);
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

let renouvellementEnCours = null;

// Demande un nouveau jeton d'accès avec le jeton de rafraîchissement (une seule demande à la fois)
function renouvelerJeton() {
  if (!renouvellementEnCours) {
    const refresh = localStorage.getItem(STORAGE_KEYS.REFRESH_TOKEN);
    renouvellementEnCours = (refresh
      ? axios.post(`${API_BASE_URL}/auth/token/refresh/`, { refresh }, { timeout: 15000 })
      : Promise.reject(new Error("Aucun jeton de rafraîchissement"))
    ).then(({ data }) => {
      localStorage.setItem(STORAGE_KEYS.TOKEN, data.access);
      if (data.refresh) localStorage.setItem(STORAGE_KEYS.REFRESH_TOKEN, data.refresh);
      return data.access;
    }).finally(() => { renouvellementEnCours = null; });
  }
  return renouvellementEnCours;
}

// Jeton refusé (401) : on le renouvelle une fois et on refait la requête ;
// si ce n'est pas possible, déconnexion et retour à la connexion (puis à la page en cours)
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const requete = error.config;
    const url = requete?.url || "";
    const renouvelable = requete && !requete._dejaRenouvelee
      && !url.includes("/auth/token/refresh/") && !url.includes("/auth/login/")
      && localStorage.getItem(STORAGE_KEYS.REFRESH_TOKEN);

    if (error.response?.status === 401 && renouvelable) {
      requete._dejaRenouvelee = true;
      try {
        const acces = await renouvelerJeton();
        requete.headers.Authorization = `Bearer ${acces}`;
        return api(requete);
      } catch {
        // Le jeton de rafraîchissement est expiré ou invalide : déconnexion ci-dessous
      }
    }

    if (error.response?.status === 401 && !url.includes("/auth/login/")) {
      localStorage.removeItem(STORAGE_KEYS.USER);
      localStorage.removeItem(STORAGE_KEYS.TOKEN);
      localStorage.removeItem(STORAGE_KEYS.REFRESH_TOKEN);

      if (!window.location.pathname.includes('/login')) {
        const suivant = window.location.pathname + window.location.search;
        window.location.href = `/login?suivant=${encodeURIComponent(suivant)}`;
      }
    }

    if (import.meta.env.DEV) {
      console.error("API Error:", {
        url: error.config?.url,
        status: error.response?.status,
        data: error.response?.data,
      });
    }

    return Promise.reject(error);
  }
);

export default api;