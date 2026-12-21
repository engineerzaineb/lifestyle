import api from "./api";

const USE_MOCK = false;

export async function fetchEvents(filters = {}) {
  if (USE_MOCK) return { results: [], count: 0 };
  const { data } = await api.get("/events/", { params: filters });
  return data;
}

export async function fetchOrganizerStats() {
  if (USE_MOCK) return null;
  const { data } = await api.get("/events/stats-organisateur/");
  return data;
}

export async function fetchOrganizerDashboard(periode = 30) {
  if (USE_MOCK) return null;
  const { data } = await api.get("/events/dashboard-detaille/", {
    params: { periode },
  });
  return data;
}

export async function fetchOrganizerDemographics() {
  if (USE_MOCK) return null;
  const { data } = await api.get("/events/demographie/");
  return data;
}

export async function fetchEvent(id, forEdit = false) {
  if (USE_MOCK) return null;
  const params = forEdit ? { edit: "true" } : {};
  const { data } = await api.get(`/events/${id}/`, { params });
  return data;
}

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

export async function fetchDiscoveries() {
  if (USE_MOCK) return { results: [], count: 0 };
  const { data } = await api.get("/events/decouvertes/");
  return data;
}

export async function fetchSuggestions(q) {
  if (USE_MOCK || !q || q.trim().length < 2) {
    return { events: [], categories: [] };
  }
  const { data } = await api.get("/events/suggestions/", { params: { q } });
  return data;
}

export async function fetchPopular() {
  if (USE_MOCK) return { results: [], count: 0 };
  const { data } = await api.get("/events/populaires/");
  return data;
}

export async function fetchSoon() {
  if (USE_MOCK) return { results: [], count: 0 };
  const { data } = await api.get("/events/bientot/");
  return data;
}

export async function fetchSimilarEvents(eventId) {
  if (USE_MOCK) return { results: [], count: 0 };
  const { data } = await api.get(`/events/${eventId}/similaires/`);
  return data;
}

function separerImage(eventData) {
  const reste = { ...(eventData || {}) };
  const cover = reste.cover;
  delete reste.cover;
  delete reste.coverPreview;
  return { reste, fichier: cover instanceof File ? cover : null };
}

export async function envoyerImage(id, fichier) {
  const fd = new FormData();
  fd.append("image", fichier);
  const { data } = await api.post(`/events/${id}/image/`, fd, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function createEvent(eventData) {
  if (USE_MOCK) return { id: Date.now(), ...eventData };
  const { reste, fichier } = separerImage(eventData);
  const { data } = await api.post("/events/", reste);
  return fichier ? envoyerImage(data.id, fichier) : data;
}

export async function updateEvent(id, eventData) {
  if (USE_MOCK) return { id, ...eventData };
  const { reste, fichier } = separerImage(eventData);
  const { data } = await api.patch(`/events/${id}/`, reste);
  return fichier ? envoyerImage(id, fichier) : data;
}

export async function deleteEvent(id) {
  if (USE_MOCK) return { success: true };
  await api.delete(`/events/${id}/`);
  return { success: true };
}

export async function fetchCategories() {
  if (USE_MOCK) return [];
  const { data } = await api.get("/categories/");
  return data.results || data;
}
 
export async function fetchMyBrouillons() {
  if (USE_MOCK) return [];
  const { data } = await api.get("/events/", { params: { mes_brouillons: "true" } });
  return data.results || data;
}

export async function createBrouillon(brouillonData) {
  if (USE_MOCK) return { id: Date.now(), ...brouillonData };
  const { reste, fichier } = separerImage(brouillonData);
  const payload = { ...reste, statut: "brouillon", is_draft: true };
  const { data } = await api.post("/events/", payload);
  return fichier ? envoyerImage(data.id, fichier) : data;
}

export async function updateBrouillon(id, brouillonData) {
  if (USE_MOCK) return { id, ...brouillonData };
  const { reste, fichier } = separerImage(brouillonData);
  const { data } = await api.patch(`/events/${id}/`, reste);
  return fichier ? envoyerImage(id, fichier) : data;
}