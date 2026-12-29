import api from "./api";

// API : centres d'intérêt officiels
export async function fetchInterets() {
  const { data } = await api.get("/auth/interets/");
  return data;
}

// API : modifier mes centres d'intérêt
export async function updateMyInterets(payload) {
  const { data } = await api.patch("/auth/me/interets/", payload);
  return data;
}