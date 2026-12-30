// Nouveau type de billet vide
export function createEmptyTicket(defaults = {}) {
  return {
    nom: "",
    prix: "",
    capacite: "",
    is_bon_plan: false,
    prix_original: "",
    pourcentage_reduction: 0,
    ...defaults,
  };
}

// Pourcentage de réduction d'un bon plan
export function calculateReduction(prixOriginal, prixActuel) {
  const original = parseFloat(prixOriginal);
  const current = parseFloat(prixActuel);

  if (!original || isNaN(original) || original <= 0) return 0;
  if (isNaN(current) || current < 0) return 0;
  if (current >= original) return 0;

  return Math.round(((original - current) / original) * 100);
}

// Modifie un champ et recalcule la réduction
export function updateTicketField(ticket, field, value) {
  const updated = { ...ticket, [field]: value };

  if (field === "prix_original" || field === "prix") {
    updated.pourcentage_reduction = calculateReduction(
      updated.prix_original,
      updated.prix
    );
  }

  if (field === "is_bon_plan" && value === false) {
    updated.prix_original = "";
    updated.pourcentage_reduction = 0;
  }

  return updated;
}

// Vérifie un type de billet
export function validateTicket(ticket, index = 0) {
  const errors = {};
  const prefix = `billet_${index}`;

  if (!ticket.nom || !ticket.nom.trim()) {
    errors[`${prefix}_nom`] = "Nom requis";
  }

  if (ticket.prix === "" || ticket.prix === null || ticket.prix === undefined) {
    errors[`${prefix}_prix`] = "Prix requis (0 si gratuit)";
  } else if (parseFloat(ticket.prix) < 0) {
    errors[`${prefix}_prix`] = "Le prix ne peut pas être négatif";
  }

  if (!ticket.capacite || parseInt(ticket.capacite) < 1) {
    errors[`${prefix}_capacite`] = "Capacité requise (minimum 1)";
  }

  if (ticket.is_bon_plan) {
    const original = parseFloat(ticket.prix_original);
    const current = parseFloat(ticket.prix);

    if (!ticket.prix_original || isNaN(original)) {
      errors[`${prefix}_prix_original`] = "Prix d'origine requis pour un bon plan";
    } else if (original <= current) {
      errors[`${prefix}_prix_original`] = "Doit être supérieur au prix actuel";
    }
  }

  return {
    isValid: Object.keys(errors).length === 0,
    errors,
  };
}

// Vérifie tous les types de billets
export function validateTickets(tickets) {
  if (!tickets || tickets.length === 0) {
    return {
      isValid: false,
      errors: { _global: "Au moins un type de billet est requis" },
    };
  }

  let allErrors = {};

  tickets.forEach((ticket, i) => {
    const { errors } = validateTicket(ticket, i);
    allErrors = { ...allErrors, ...errors };
  });

  return {
    isValid: Object.keys(allErrors).length === 0,
    errors: allErrors,
  };
}

// Capacité totale
export function getTotalCapacity(tickets) {
  if (!tickets || tickets.length === 0) return 0;
  return tickets.reduce((total, t) => total + (parseInt(t.capacite) || 0), 0);
}

// Prix le plus bas
export function getMinPrice(tickets) {
  if (!tickets || tickets.length === 0) return 0;
  const prices = tickets
    .map((t) => parseFloat(t.prix))
    .filter((p) => !isNaN(p) && p >= 0);
  return prices.length > 0 ? Math.min(...prices) : 0;
}

// Vrai s'il y a un bon plan
export function hasBonPlan(tickets) {
  if (!tickets || tickets.length === 0) return false;
  return tickets.some((t) => t.is_bon_plan && t.pourcentage_reduction > 0);
}

// Plus grande réduction
export function getMaxReduction(tickets) {
  if (!tickets || tickets.length === 0) return 0;
  const reductions = tickets
    .filter((t) => t.is_bon_plan)
    .map((t) => t.pourcentage_reduction || 0);
  return reductions.length > 0 ? Math.max(...reductions) : 0;
}

// Types de billets en bon plan
export function getDeals(tickets) {
  if (!tickets || tickets.length === 0) return [];
  return tickets.filter((t) => t.is_bon_plan && t.pourcentage_reduction > 0);
}

// Prépare les types de billets à enregistrer
export function formatTicketsForAPI(tickets) {
  return tickets.map((t) => {
    const formatted = {
      // Billet déjà enregistré : son identifiant permet de le modifier sans le recréer
      ...(Number.isInteger(t.id) ? { id: t.id } : {}),
      nom: t.nom.trim(),
      prix: parseFloat(t.prix) || 0,
      capacite: parseInt(t.capacite) || 0,
      is_bon_plan: !!t.is_bon_plan,
    };

    if (t.is_bon_plan && t.prix_original) {
      formatted.prix_original = parseFloat(t.prix_original);
    }

    return formatted;
  });
}

// Lit les types de billets reçus du serveur
export function parseTicketsFromAPI(apiTickets) {
  if (!apiTickets || !Array.isArray(apiTickets)) {
    return [createEmptyTicket({ nom: "Standard" })];
  }

  return apiTickets.map((t) => ({
    nom: t.nom || "",
    prix: t.prix?.toString() || "",
    capacite: t.capacite?.toString() || "",
    is_bon_plan: !!t.is_bon_plan,
    prix_original: t.prix_original?.toString() || "",
    pourcentage_reduction: t.prix_original
      ? calculateReduction(t.prix_original, t.prix)
      : 0,
  }));
}

// Total d'une sélection de billets
export function calculateBookingTotal(selections, tickets) {
  if (!selections || !tickets) return 0;

  return selections.reduce((total, sel) => {
    const ticket = tickets.find((t) => t.id === sel.ticketId || t.nom === sel.nom);
    if (!ticket) return total;
    const prix = parseFloat(ticket.prix) || 0;
    return total + prix * sel.quantity;
  }, 0);
}