import api from "./api";

// API : ajouter aux favoris
export async function addFavori(eventId) {
  const { data } = await api.post("/favoris/", { event_id: eventId });
  return data;
}

// API : retirer des favoris
export async function removeFavori(eventId) {
  const { data } = await api.delete(`/favoris/${eventId}/`);
  return data;
}

// Ajoute ou retire selon l'état actuel
export async function toggleFavori(eventId, isCurrentlyFavori) {
  return isCurrentlyFavori ? removeFavori(eventId) : addFavori(eventId);
}

// API : liste des favoris
export async function fetchFavoris() {
  const { data } = await api.get("/favoris/");
  return data.results || data;
}