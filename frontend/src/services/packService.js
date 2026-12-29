import api from "./api";

// Admin : liste des packs
export async function fetchAdminPacks() {
  const { data } = await api.get("/auth/admin/packs/");
  return data.results || data;
}

// Admin : détail d'un pack
export async function fetchAdminPack(id) {
  const { data } = await api.get(`/auth/admin/packs/${id}/`);
  return data;
}

// Admin : créer un pack
export async function createPack(payload) {
  const { data } = await api.post("/auth/admin/packs/", payload);
  return data;
}

// Admin : modifier un pack
export async function updatePack(id, payload) {
  const { data } = await api.patch(`/auth/admin/packs/${id}/`, payload);
  return data;
}

// Admin : supprimer un pack
export async function deletePack(id) {
  const { data } = await api.delete(`/auth/admin/packs/${id}/`);
  return data;
}

// Admin : liste des abonnements
export async function fetchAdminAbonnements() {
  const { data } = await api.get("/auth/admin/abonnements/");
  return data.results || data;
}

// Admin : attribuer un pack
export async function assignerPack(userId, packId) {
  const { data } = await api.post(`/auth/admin/users/${userId}/assigner-pack/`, {
    pack_id: packId,
  });
  return data;
}

// Admin : retirer un pack
export async function retirerPack(userId) {
  const { data } = await api.post(`/auth/admin/users/${userId}/retirer-pack/`);
  return data;
}

// Packs disponibles
export async function fetchPacks() {
  const { data } = await api.get("/auth/packs/");
  return data.results || data;
}

// Mon abonnement
export async function fetchMonAbonnement() {
  const { data } = await api.get("/auth/mon-abonnement/");
  return data;
}