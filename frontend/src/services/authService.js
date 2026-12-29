import api from "./api";

const USE_MOCK = false;

// API : connexion par e-mail et mot de passe
export async function login(credentials) {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 800));
    let role = "utilisateur";
    if (credentials.email.includes("admin")) role = "admin";
    else if (credentials.email.includes("organizer") || credentials.email.includes("client")) role = "client";
    return {
      user: { id: 1, email: credentials.email, nom: "Démo", prenom: credentials.email.split("@")[0], role, ville: "Tunis" },
      access: "mock-jwt-access-token",
      refresh: "mock-jwt-refresh-token",
    };
  }

  const { data } = await api.post("/auth/login/", credentials);
  return data;
}

// API : inscription
export async function register(userData) {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 1000));
    return {
      user: { id: Date.now(), ...userData },
      access: "mock-jwt-access-token",
      refresh: "mock-jwt-refresh-token",
    };
  }

  const { data } = await api.post("/auth/register/", userData);
  return data;
}

// API : connexion avec Google
export async function loginWithGoogle(token, type = "id_token") {
  const { data } = await api.post("/auth/social/google/", { token, type });
  return data;
}

// API : connexion avec Facebook
export async function loginWithFacebook(token) {
  const { data } = await api.post("/auth/social/facebook/", { token });
  return data;
}

// API : déconnexion
export async function logout() {
  if (USE_MOCK) {
    return { success: true };
  }

  const refresh = localStorage.getItem("lifestyle_refresh_token");

  if (!refresh) {
    return { success: true };
  }

  try {
    const { data } = await api.post("/auth/logout/", { refresh });
    return data;
  } catch (err) {
    console.warn("Logout API failed, but proceeding with local logout");
    return { success: true };
  }
}

// API : profil de l'utilisateur connecté
export async function getCurrentUser() {
  if (USE_MOCK) {
    return null;
  }

  const { data } = await api.get("/auth/me/");
  return data;
}

// API : mettre à jour la position
export async function updateLocation(location) {
  if (USE_MOCK) {
    return { success: true };
  }

  const { data } = await api.patch("/auth/me/location/", {
    latitude: location.latitude,
    longitude: location.longitude,
    source: location.source || "login",
  });
  return data;
}

// API : historique des positions
export async function getMyLocations() {
  if (USE_MOCK) {
    return [];
  }

  const { data } = await api.get("/auth/me/locations/");
  return data.results || data;
}
// API : ma demande d'organisateur
export async function getMyDemandeOrganisateur() {
  if (USE_MOCK) {
    return null;
  }

  try {
    const { data } = await api.get("/auth/demande-organisateur/");
    return data;
  } catch (err) {
    if (err.response?.status === 404) {
      return null;
    }
    throw err;
  }
}

// API : historique de mes demandes
export async function fetchMonHistoriqueDemandes() {
  if (USE_MOCK) return [];
  const { data } = await api.get("/auth/demande-organisateur/historique/");
  return data.results || data;
}

// API : envoyer une demande d'organisateur
export async function createDemandeOrganisateur(demandeData) {
  if (USE_MOCK) {
    return { id: Date.now(), statut: "en_attente" };
  }

  const isFormData = demandeData instanceof FormData;
  const config = isFormData
    ? { headers: { "Content-Type": "multipart/form-data" } }
    : {};

  const { data } = await api.post("/auth/demande-organisateur/", demandeData, config);
  return data;
}

// API : annuler ma demande
export async function cancelMyDemandeOrganisateur() {
  if (USE_MOCK) {
    return { detail: "Demande annulée" };
  }

  const { data } = await api.delete("/auth/demande-organisateur/");
  return data;
}
 
// API : demander la réinitialisation du mot de passe
export async function requestPasswordReset(email) {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 500));
    return { detail: "Email envoyé" };
  }

  const { data } = await api.post("/auth/password-reset/", { email });
  return data;
}
// API : modifier le profil
export async function updateProfile(payload) {
  const { data } = await api.patch("/auth/me/", payload);
  return data;
}

// API : changer de mot de passe
export async function changePassword(oldPassword, newPassword) {
  const { data } = await api.post("/auth/me/password/", {
    old_password: oldPassword,
    new_password: newPassword,
  });
  return data;
}

// API : choisir un nouveau mot de passe
export async function confirmPasswordReset(uid, token, newPassword) {
  const { data } = await api.post("/auth/password-reset/confirm/", {
    uid,
    token,
    new_password: newPassword,
  });
  return data;
}