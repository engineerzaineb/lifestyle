import api from "./api";

const USE_MOCK = false;

// Mes événements d'organisateur
export async function fetchMyEvents() {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 400));
    const { mockEvents } = await import("../mocks/mockEvents");
    return generateMockOrganizerEvents(mockEvents);
  }

  const { data } = await api.get("/events/", { params: { mes_events: true } });
  return data.results || [];
}

// Événements d'exemple pour l'organisateur
function generateMockOrganizerEvents(baseEvents) {
  const statuses = ["publie", "brouillon", "en_attente", "brouillon", "brouillon", "termine"];

  return baseEvents.map((e, i) => ({
    ...e,
    statut: statuses[i] || "brouillon",
    vues: Math.floor(Math.random() * 3000) + 500,
    inscriptions: Math.max(0, e.capacite_totale - (e.places_restantes || 0)),
    revenue: Math.max(0, e.capacite_totale - (e.places_restantes || 0)) * (e.prix_min || 25),
    created_at: new Date(Date.now() - i * 86400000 * 5).toISOString(),
  }));
}

export const STATUS_TABS = [
  { id: "all", label: "Tous", statuses: null },
  { id: "publie", label: "Publiés", statuses: ["publie"], color: "success" },
  { id: "en_attente", label: "En attente", statuses: ["en_attente"], color: "warning" },
  { id: "brouillon", label: "Brouillons", statuses: ["brouillon"], color: "neutral" },
  { id: "termine", label: "Terminés", statuses: ["termine"], color: "neutral" },
  { id: "refuse", label: "Refusés", statuses: ["refuse", "annule"], color: "danger" },
];

// Événements de l'onglet choisi
export function filterByStatusTab(events, tabId) {
  if (!events) return [];
  const tab = STATUS_TABS.find((t) => t.id === tabId);

  if (!tab || !tab.statuses) return events;

  return events.filter((e) => tab.statuses.includes(e.statut));
}

// Nombre d'événements par statut
export function countByStatus(events) {
  if (!events) return {};
  const counts = { all: events.length };

  STATUS_TABS.forEach((tab) => {
    if (tab.statuses) {
      counts[tab.id] = events.filter((e) => tab.statuses.includes(e.statut)).length;
    }
  });

  return counts;
}

// Totaux de l'organisateur (vues, inscriptions, revenus)
export function calculateGlobalStats(events) {
  if (!events || events.length === 0) {
    return {
      totalEvents: 0,
      publishedEvents: 0,
      totalViews: 0,
      totalRegistrations: 0,
      totalRevenue: 0,
      avgFillRate: 0,
    };
  }

  const published = events.filter((e) => e.statut === "publie");

  const totalViews = events.reduce((sum, e) => sum + (e.vues || 0), 0);
  const totalRegistrations = events.reduce((sum, e) => sum + (e.inscriptions || 0), 0);
  const totalRevenue = events.reduce((sum, e) => sum + (e.revenue || 0), 0);

  let avgFillRate = 0;
  if (published.length > 0) {
    const totalFill = published.reduce((sum, e) => {
      if (!e.capacite_totale) return sum;
      return sum + ((e.inscriptions || 0) / e.capacite_totale) * 100;
    }, 0);
    avgFillRate = Math.round(totalFill / published.length);
  }

  return {
    totalEvents: events.length,
    publishedEvents: published.length,
    totalViews,
    totalRegistrations,
    totalRevenue,
    avgFillRate,
  };
}

// Recherche dans les événements de l'organisateur
export function searchEvents(events, query) {
  if (!query || !events) return events;
  const q = query.toLowerCase().trim();
  return events.filter(
    (e) =>
      e.titre?.toLowerCase().includes(q) ||
      e.lieu?.toLowerCase().includes(q) ||
      e.ville?.toLowerCase().includes(q)
  );
}

export const ORGANIZER_SORT_OPTIONS = [
  { value: "recent", label: "Plus récents" },
  { value: "oldest", label: "Plus anciens" },
  { value: "popular", label: "Plus populaires" },
  { value: "revenue", label: "Revenus (décroissant)" },
  { value: "date_event", label: "Date événement" },
];

// Trie les événements de l'organisateur
export function sortOrganizerEvents(events, sortBy) {
  if (!events) return [];
  const sorted = [...events];

  switch (sortBy) {
    case "oldest":
      return sorted.sort((a, b) => new Date(a.created_at) - new Date(b.created_at));
    case "popular":
      return sorted.sort((a, b) => (b.vues || 0) - (a.vues || 0));
    case "revenue":
      return sorted.sort((a, b) => (b.revenue || 0) - (a.revenue || 0));
    case "date_event":
      return sorted.sort((a, b) => new Date(a.date_evenement) - new Date(b.date_evenement));
    case "recent":
    default:
      return sorted.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
  }
}

// Libellé et couleur du statut
export function getStatusDisplay(statut) {
  const map = {
    publie: { label: "Publié", color: "success" },
    en_attente: { label: "En attente", color: "warning" },
    brouillon: { label: "Brouillon", color: "neutral" },
    refuse: { label: "Refusé", color: "danger" },
    annule: { label: "Annulé", color: "danger" },
    termine: { label: "Terminé", color: "neutral" },
  };
  return map[statut] || { label: statut, color: "neutral" };
}

// Actions possibles selon le statut
export function getAvailableActions(statut) {
  const actions = {
    publie: ["view", "edit", "duplicate", "stats", "highlight", "cancel"],
    en_attente: ["view", "edit", "duplicate", "delete"],
    brouillon: ["edit", "duplicate", "publish", "delete"],
    refuse: ["view", "edit", "duplicate", "delete"],
    annule: ["view", "duplicate", "delete"],
    termine: ["view", "duplicate", "stats"],
  };
  return actions[statut] || [];
}

// Supprimer mon événement
export async function deleteMyEvent(eventId) {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 400));
    return { success: true };
  }

  await api.delete(`/events/${eventId}/`);
  return { success: true };
}

// Dupliquer un événement
export async function duplicateEvent(eventId) {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 400));
    return { id: Date.now(), success: true };
  }

  const { data } = await api.post(`/events/${eventId}/duplicate/`);
  return data;
}

// Annuler un événement
// Quota de mises en avant du mois et événements à la une
export async function fetchMisesEnAvant() {
  if (USE_MOCK) return { quota: { limite: 0, utilisees: 0, restantes: 0 }, actives: [] };
  const { data } = await api.get("/events/mises-en-avant/");
  return data;
}

// Mettre un événement à la une pendant 7 jours
export async function mettreEnAvant(eventId) {
  const { data } = await api.post(`/events/${eventId}/mettre-en-avant/`);
  return data;
}

export async function cancelEvent(eventId, reason = "") {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 400));
    return { success: true };
  }

  const { data } = await api.post(`/events/${eventId}/cancel/`, { reason });
  return data;
}

// Soumettre un brouillon à validation
export async function publishDraft(eventId) {
  if (USE_MOCK) {
    await new Promise((r) => setTimeout(r, 400));
    return { success: true };
  }

  const { data } = await api.post(`/events/${eventId}/publish/`);
  return data;
}