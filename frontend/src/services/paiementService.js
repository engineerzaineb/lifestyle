import api from "./api";

// État du paiement au retour de Stripe
export async function verifierPaiement(sessionId) {
  const { data } = await api.get(`/paiements/session/${encodeURIComponent(sessionId)}/`);
  return data;
}

// Annuler un paiement en cours
export async function annulerPaiement(sessionId) {
  const { data } = await api.post(`/paiements/session/${encodeURIComponent(sessionId)}/annuler/`);
  return data;
}

// Payer un pack (renvoie le lien Stripe)
export async function payerPack(packId) {
  const { data } = await api.post("/paiements/pack/", { pack_id: packId });
  return data;
}

// Historique de mes paiements
export async function fetchMesPaiements(type = "") {
  const { data } = await api.get("/paiements/", { params: type ? { type } : {} });
  return data;
}

// Consulter un billet par son code
export async function consulterBillet(code) {
  const { data } = await api.get(`/billets/${encodeURIComponent(code.trim())}/`);
  return data;
}

// Valider un billet à l'entrée
export async function validerBillet(code) {
  const { data } = await api.post(`/billets/${encodeURIComponent(code.trim())}/valider/`);
  return data;
}
