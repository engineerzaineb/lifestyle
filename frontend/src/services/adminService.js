import api from "./api";

export async function fetchDemandes(statut = null) {
  const params = statut ? { statut } : {};
  const { data } = await api.get("/auth/admin/demandes-organisateur/", { params });
  return data.results || data;
}

export async function fetchDemandeDetail(id) {
  const { data } = await api.get(`/auth/admin/demandes-organisateur/${id}/`);
  return data;
}

export async function validerDemande(id) {
  const { data } = await api.post(`/auth/admin/demandes-organisateur/${id}/valider/`);
  return data;
}

export async function refuserDemande(id, motif) {
  const { data } = await api.post(`/auth/admin/demandes-organisateur/${id}/refuser/`, { motif });
  return data;
}

export async function fetchEventsAModerer(statut = "en_attente") {
  const { data } = await api.get("/events/", { params: { statut } });
  return data.results || data;
}

export async function validerEvent(id) {
  const { data } = await api.post(`/events/${id}/valider/`);
  return data;
}

export async function refuserEvent(id, motif) {
  const { data } = await api.post(`/events/${id}/refuser/`, { motif });
  return data;
}

export async function supprimerEvent(id) {
  await api.delete(`/events/${id}/`);
}

export async function fetchUsers(filters = {}) {
  const params = {};
  if (filters.q && filters.q.trim().length >= 2) params.q = filters.q.trim();
  if (filters.role) params.role = filters.role;
  if (filters.is_organisateur) params.is_organisateur = filters.is_organisateur;
  if (filters.is_active) params.is_active = filters.is_active;

  const { data } = await api.get("/auth/admin/users/", { params });
  return data.results || data;
}

export async function toggleUserActive(id) {
  const { data } = await api.post(`/auth/admin/users/${id}/toggle-active/`);
  return data;
}

export async function toggleUserOrganisateur(id) {
  const { data } = await api.post(`/auth/admin/users/${id}/toggle-organisateur/`);
  return data;
}

export async function fetchCategories(statut = null) {
  const params = statut ? { statut } : {};
  const { data } = await api.get("/categories/", { params });
  return data.results || data;
}

export async function createCategorie(payload) {
  const { data } = await api.post("/categories/", payload);
  return data;
}

export async function updateCategorie(id, payload) {
  const { data } = await api.patch(`/categories/${id}/`, payload);
  return data;
}

export async function deleteCategorie(id) {
  await api.delete(`/categories/${id}/`);
}

export async function validerCategorie(id) {
  const { data } = await api.post(`/categories/${id}/valider/`);
  return data;
}

export async function refuserCategorie(id, motif = "") {
  const { data } = await api.post(`/categories/${id}/refuser/`, { motif });
  return data;
}

export async function fetchAdminStats() {
  const { data } = await api.get("/auth/admin/stats/");
  return data;
}

export async function fetchPacks(isActif = null) {
  const params = isActif ? { is_actif: isActif } : {};
  const { data } = await api.get("/auth/admin/packs/", { params });
  return data.results || data;
}

export async function createPack(payload) {
  const { data } = await api.post("/auth/admin/packs/", payload);
  return data;
}

export async function updatePack(id, payload) {
  const { data } = await api.patch(`/auth/admin/packs/${id}/`, payload);
  return data;
}

export async function deletePack(id) {
  await api.delete(`/auth/admin/packs/${id}/`);
}

export async function assignerPack(userId, packId) {
  const { data } = await api.post(`/auth/admin/users/${userId}/abonnement/`, { pack_id: packId });
  return data;
}

export async function retirerPack(userId) {
  const { data } = await api.delete(`/auth/admin/users/${userId}/abonnement/`);
  return data;
}

export async function fetchJournal(filters = {}) {
  const params = {};
  Object.entries(filters).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") params[k] = v;
  });
  const { data } = await api.get("/auth/admin/journal/", { params });
  return data;
}
