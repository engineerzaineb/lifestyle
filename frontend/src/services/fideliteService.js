import api from "./api";

export async function fetchMonPalier() {
  const { data } = await api.get("/fidelite/me/");
  return data;
}