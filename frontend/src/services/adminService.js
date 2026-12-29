import api from "./api";

// API admin : liste des demandes d'organisateur
export async function fetchDemandes(statut = null) {
  const params = statut ? { statut } : {};
  const { data } = await api.get("/auth/admin/demandes-organisateur/", { params });
  return data.results || data;
}

// API admin : détail d'une demande
export async function fetchDemandeDetail(id) {
  const { data } = await api.get(`/auth/admin/demandes-organisateur/${id}/`);
  return data;
}

// API admin : accepter une demande
export async function validerDemande(id) {
  const { data } = await api.post(`/auth/admin/demandes-organisateur/${id}/valider/`);
  return data;
}

// API admin : refuser une demande
export async function refuserDemande(id, motif) {
  const { data } = await api.post(`/auth/admin/demandes-organisateur/${id}/refuser/`, { motif });
  return data;
}

// API admin : événements à modérer
export async function fetchEventsAModerer(statut = "en_attente") {
  const { data } = await api.get("/events/", { params: { statut } });
  return data.results || data;
}

// API admin : valider un événement
export async function validerEvent(id) {
  const { data } = await api.post(`/events/${id}/valider/`);
  return data;
}

// API admin : refuser un événement
export async function refuserEvent(id, motif) {
  const { data } = await api.post(`/events/${id}/refuser/`, { motif });
  return data;
}

// API admin : supprimer un événement
export async function supprimerEvent(id) {
  await api.delete(`/events/${id}/`);
}

// API admin : liste des utilisateurs avec filtres
export async function fetchUsers(filters = {}) {
  const params = {};
  if (filters.q && filters.q.trim().length >= 2) params.q = filters.q.trim();
  if (filters.role) params.role = filters.role;
  if (filters.is_organisateur) params.is_organisateur = filters.is_organisateur;
  if (filters.is_active) params.is_active = filters.is_active;

  const { data } = await api.get("/auth/admin/users/", { params });
  return data.results || data;
}

// API admin : activer ou désactiver un compte
export async function toggleUserActive(id) {
  const { data } = await api.post(`/auth/admin/users/${id}/toggle-active/`);
  return data;
}

// API admin : donner ou retirer le statut d'organisateur
export async function toggleUserOrganisateur(id) {
  const { data } = await api.post(`/auth/admin/users/${id}/toggle-organisateur/`);
  return data;
}

// API admin : liste des catégories
export async function fetchCategories(statut = null) {
  const params = statut ? { statut } : {};
  const { data } = await api.get("/categories/", { params });
  return data.results || data;
}

// API admin : créer une catégorie
export async function createCategorie(payload) {
  const { data } = await api.post("/categories/", payload);
  return data;
}

// API admin : modifier une catégorie
export async function updateCategorie(id, payload) {
  const { data } = await api.patch(`/categories/${id}/`, payload);
  return data;
}

// API admin : supprimer une catégorie
export async function deleteCategorie(id) {
  await api.delete(`/categories/${id}/`);
}

// API admin : valider une catégorie
export async function validerCategorie(id) {
  const { data } = await api.post(`/categories/${id}/valider/`);
  return data;
}

// API admin : refuser une catégorie
export async function refuserCategorie(id, motif = "") {
  const { data } = await api.post(`/categories/${id}/refuser/`, { motif });
  return data;
}

// API admin : chiffres du tableau de bord
export async function fetchAdminStats() {
  const { data } = await api.get("/auth/admin/stats/");
  return data;
}

// API admin : liste des packs
export async function fetchPacks(isActif = null) {
  const params = isActif ? { is_actif: isActif } : {};
  const { data } = await api.get("/auth/admin/packs/", { params });
  return data.results || data;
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
  await api.delete(`/auth/admin/packs/${id}/`);
}

// API admin : attribuer un pack
export async function assignerPack(userId, packId) {
  const { data } = await api.post(`/auth/admin/users/${userId}/abonnement/`, { pack_id: packId });
  return data;
}

// API admin : retirer un pack
export async function retirerPack(userId) {
  const { data } = await api.delete(`/auth/admin/users/${userId}/abonnement/`);
  return data;
}

// API admin : journal d'activité avec filtres
export async function fetchJournal(filters = {}) {
  const params = {};
  Object.entries(filters).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") params[k] = v;
  });
  const { data } = await api.get("/auth/admin/journal/", { params });
  return data;
}
