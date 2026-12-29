import api from "./api";

// API admin : liste des packs
export async function fetchAdminPacks() {
  const { data } = await api.get("/auth/admin/packs/");
  return data.results || data;
}

// API admin : détail d'un pack
export async function fetchAdminPack(id) {
  const { data } = await api.get(`/auth/admin/packs/${id}/`);
  return data;
}

// API admin : créer un pack
export async function createPack(payload) {
  const { data } = await api.post("/auth/admin/packs/", payload);
  return data;
}

// API admin : modifier un pack
export async function updatePack(id, payload) {
  const { data } = await api.patch(`/auth/admin/packs/${id}/`, payload);
  return data;
}

// API admin : supprimer un pack
export async function deletePack(id) {
  const { data } = await api.delete(`/auth/admin/packs/${id}/`);
  return data;
}

// API admin : liste des abonnements
export async function fetchAdminAbonnements() {
  const { data } = await api.get("/auth/admin/abonnements/");
  return data.results || data;
}

// API admin : attribuer un pack
export async function assignerPack(userId, packId) {
  const { data } = await api.post(`/auth/admin/users/${userId}/assigner-pack/`, {
    pack_id: packId,
  });
  return data;
}

// API admin : retirer un pack
export async function retirerPack(userId) {
  const { data } = await api.post(`/auth/admin/users/${userId}/retirer-pack/`);
  return data;
}

// API : packs disponibles
export async function fetchPacks() {
  const { data } = await api.get("/auth/packs/");
  return data.results || data;
}

// API : mon abonnement
export async function fetchMonAbonnement() {
  const { data } = await api.get("/auth/mon-abonnement/");
  return data;
}