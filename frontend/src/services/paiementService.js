import api from "./api";

export async function verifierPaiement(sessionId) {
  const { data } = await api.get(`/paiements/session/${encodeURIComponent(sessionId)}/`);
  return data;
}

export async function annulerPaiement(sessionId) {
  const { data } = await api.post(`/paiements/session/${encodeURIComponent(sessionId)}/annuler/`);
  return data;
}

export async function payerPack(packId) {
  const { data } = await api.post("/paiements/pack/", { pack_id: packId });
  return data;
}

export async function fetchMesPaiements(type = "") {
  const { data } = await api.get("/paiements/", { params: type ? { type } : {} });
  return data;
}

export async function consulterBillet(code) {
  const { data } = await api.get(`/billets/${encodeURIComponent(code.trim())}/`);
  return data;
}

export async function validerBillet(code) {
  const { data } = await api.post(`/billets/${encodeURIComponent(code.trim())}/valider/`);
  return data;
}
