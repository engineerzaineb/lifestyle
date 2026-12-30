import api from "./api";

const USE_MOCK = false;

// Liste des événements avec filtres
export async function fetchEvents(filters = {}) {
  if (USE_MOCK) return { results: [], count: 0 };
  const { data } = await api.get("/events/", { params: filters });
  return data;
}

// Statistiques de l'organisateur
export async function fetchOrganizerStats() {
  if (USE_MOCK) return null;
  const { data } = await api.get("/events/stats-organisateur/");
  return data;
}

// Tableau de bord détaillé de l'organisateur
export async function fetchOrganizerDashboard(periode = 30) {
  if (USE_MOCK) return null;
  const { data } = await api.get("/events/dashboard-detaille/", {
    params: { periode },
  });
  return data;
}

// Profil du public de l'organisateur
export async function fetchOrganizerDemographics() {
  if (USE_MOCK) return null;
  const { data } = await api.get("/events/demographie/");
  return data;
}

// Détail d'un événement
export async function fetchEvent(id, forEdit = false) {
  if (USE_MOCK) return null;
  const params = forEdit ? { edit: "true" } : {};
  const { data } = await api.get(`/events/${id}/`, { params });
  return data;
}

// Recommandations personnalisées
export async function fetchRecommendations() {
  if (USE_MOCK) return { results: [], count: 0 };
  try {
    const { data } = await api.get("/events/recommandations-perso/");
    return data;
  } catch {
    const { data } = await api.get("/events/recommandations/");
    return data;
  }
}

// Découvertes (hors centres d'intérêt)
export async function fetchDiscoveries() {
  if (USE_MOCK) return { results: [], count: 0 };
  const { data } = await api.get("/events/decouvertes/");
  return data;
}

// Suggestions de la barre de recherche
export async function fetchSuggestions(q) {
  if (USE_MOCK || !q || q.trim().length < 2) {
    return { events: [], categories: [] };
  }
  const { data } = await api.get("/events/suggestions/", { params: { q } });
  return data;
}

// Événements populaires
export async function fetchPopular() {
  if (USE_MOCK) return { results: [], count: 0 };
  const { data } = await api.get("/events/populaires/");
  return data;
}

// Section « incontournables » de l'accueil : à la une (pack), bons plans, populaires
export async function fetchIncontournables() {
  if (USE_MOCK) return { results: [], count: 0 };
  const { data } = await api.get("/events/incontournables/");
  return data;
}

// Événements des 7 prochains jours
export async function fetchSoon() {
  if (USE_MOCK) return { results: [], count: 0 };
  const { data } = await api.get("/events/bientot/");
  return data;
}

// Événements similaires
export async function fetchSimilarEvents(eventId) {
  if (USE_MOCK) return { results: [], count: 0 };
  const { data } = await api.get(`/events/${eventId}/similaires/`);
  return data;
}

// Sépare l'image des autres données de l'événement
function separerImage(eventData) {
  const reste = { ...(eventData || {}) };
  const cover = reste.cover;
  delete reste.cover;
  delete reste.coverPreview;
  return { reste, fichier: cover instanceof File ? cover : null };
}

// Envoyer l'image d'un événement
export async function envoyerImage(id, fichier) {
  const fd = new FormData();
  fd.append("image", fichier);
  const { data } = await api.post(`/events/${id}/image/`, fd, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

// Créer un événement (puis envoyer son image)
export async function createEvent(eventData) {
  if (USE_MOCK) return { id: Date.now(), ...eventData };
  const { reste, fichier } = separerImage(eventData);
  const { data } = await api.post("/events/", reste);
  return fichier ? envoyerImage(data.id, fichier) : data;
}

// Modifier un événement
export async function updateEvent(id, eventData) {
  if (USE_MOCK) return { id, ...eventData };
  const { reste, fichier } = separerImage(eventData);
  const { data } = await api.patch(`/events/${id}/`, reste);
  return fichier ? envoyerImage(id, fichier) : data;
}

// Supprimer un événement
export async function deleteEvent(id) {
  if (USE_MOCK) return { success: true };
  await api.delete(`/events/${id}/`);
  return { success: true };
}

// Liste des catégories
export async function fetchCategories() {
  if (USE_MOCK) return [];
  const { data } = await api.get("/categories/");
  return data.results || data;
}
 
// Mes brouillons
export async function fetchMyBrouillons() {
  if (USE_MOCK) return [];
  const { data } = await api.get("/events/", { params: { mes_brouillons: "true" } });
  return data.results || data;
}

// Créer un brouillon
export async function createBrouillon(brouillonData) {
  if (USE_MOCK) return { id: Date.now(), ...brouillonData };
  const { reste, fichier } = separerImage(brouillonData);
  const payload = { ...reste, statut: "brouillon", is_draft: true };
  const { data } = await api.post("/events/", payload);
  return fichier ? envoyerImage(data.id, fichier) : data;
}

// Modifier un brouillon
export async function updateBrouillon(id, brouillonData) {
  if (USE_MOCK) return { id, ...brouillonData };
  const { reste, fichier } = separerImage(brouillonData);
  const { data } = await api.patch(`/events/${id}/`, reste);
  return fichier ? envoyerImage(id, fichier) : data;
}