import api from "./api";

// Sélection vide (0 billet par type)
export function createEmptySelection(tickets) {
  if (!tickets) return {};
  const sel = {};
  tickets.forEach((t) => {
    sel[t.id || t.nom] = 0;
  });
  return sel;
}

// Change la quantité d'un type de billet (10 au maximum)
export function updateQuantity(selection, ticketKey, delta, maxPerTicket = 10) {
  const current = selection[ticketKey] || 0;
  const newValue = Math.max(0, Math.min(maxPerTicket, current + delta));
  return { ...selection, [ticketKey]: newValue };
}

// Nombre total de billets choisis
export function getTotalQuantity(selection) {
  if (!selection) return 0;
  return Object.values(selection).reduce((sum, q) => sum + (q || 0), 0);
}

// Prix total de la sélection
export function calculateTotal(selection, tickets) {
  if (!tickets || !selection) return 0;

  return tickets.reduce((total, ticket) => {
    const key = ticket.id || ticket.nom;
    const qty = selection[key] || 0;
    const prix = parseFloat(ticket.prix) || 0;
    return total + qty * prix;
  }, 0);
}

// Économie réalisée grâce aux bons plans
export function calculateSavings(selection, tickets) {
  if (!tickets || !selection) return 0;

  return tickets.reduce((total, ticket) => {
    if (!ticket.is_bon_plan || !ticket.prix_original) return total;
    const key = ticket.id || ticket.nom;
    const qty = selection[key] || 0;
    const original = parseFloat(ticket.prix_original) || 0;
    const current = parseFloat(ticket.prix) || 0;
    return total + qty * (original - current);
  }, 0);
}

// Vrai si au moins un billet est choisi
export function isSelectionValid(selection) {
  return getTotalQuantity(selection) > 0;
}

// Prépare les billets choisis pour la réservation
export function formatSelectionForAPI(selection, tickets) {
  if (!tickets || !selection) return [];
  return tickets
    .map((ticket) => {
      const key = ticket.id || ticket.nom;
      const qty = selection[key] || 0;
      if (qty === 0) return null;
      return {
        type_billet: ticket.id,
        quantite: qty,
      };
    })
    .filter(Boolean);
}

// Créer une réservation
export async function createReservation(eventId, selection, tickets) {
  const payload = {
    event_id: eventId,
    items: formatSelectionForAPI(selection, tickets),
  };
  const { data } = await api.post("/reservations/", payload);
  return data;
}