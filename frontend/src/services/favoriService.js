import api from "./api";

export async function addFavori(eventId) {
  const { data } = await api.post("/favoris/", { event_id: eventId });
  return data;
}

export async function removeFavori(eventId) {
  const { data } = await api.delete(`/favoris/${eventId}/`);
  return data;
}

export async function toggleFavori(eventId, isCurrentlyFavori) {
  return isCurrentlyFavori ? removeFavori(eventId) : addFavori(eventId);
}

export async function fetchFavoris() {
  const { data } = await api.get("/favoris/");
  return data.results || data;
}