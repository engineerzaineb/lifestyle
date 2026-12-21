import api from "./api";

export async function fetchInterets() {
  const { data } = await api.get("/auth/interets/");
  return data;
}

export async function updateMyInterets(payload) {
  const { data } = await api.patch("/auth/me/interets/", payload);
  return data;
}