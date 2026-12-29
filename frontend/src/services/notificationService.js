import api from "./api";

// API : liste paginée des notifications
export async function fetchNotifications({ page = 1, filtre = "toutes" } = {}) {
  const params = { page };
  if (filtre === "non_lues") params.filtre = "non_lues";
  const { data } = await api.get("/notifications/", { params });
  return data;
}

// API : marquer les notifications comme vues
export async function marquerVues() {
  const { data } = await api.post("/notifications/vues/");
  return data;
}

// API : marquer une notification comme lue
export async function marquerLue(id) {
  const { data } = await api.post(`/notifications/${id}/lue/`);
  return data;
}

// API : tout marquer comme lu
export async function toutMarquerLu() {
  const { data } = await api.post("/notifications/tout-lu/");
  return data;
}
