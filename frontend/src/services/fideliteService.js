import api from "./api";

// Mon palier de fidélité
export async function fetchMonPalier() {
  const { data } = await api.get("/fidelite/me/");
  return data;
}