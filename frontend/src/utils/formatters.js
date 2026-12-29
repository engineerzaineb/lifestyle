// Date au format français
export function formatDate(date, options = {}) {
  if (!date) return "";
  const d = new Date(date);
  if (isNaN(d)) return "";

  const { withTime = false, short = false } = options;

  if (short) {
    return d.toLocaleDateString("fr-FR", {
      day: "numeric",
      month: "short",
    });
  }

  const formatOptions = {
    weekday: "short",
    day: "numeric",
    month: "short",
  };

  if (withTime) {
    formatOptions.hour = "2-digit";
    formatOptions.minute = "2-digit";
  }

  return d.toLocaleDateString("fr-FR", formatOptions);
}

// Prix lisible (« Gratuit » ou en DT)
export function formatPrice(price) {
  if (price === 0 || price === "0") return "Gratuit";
  if (!price) return "—";
  return `${price} DT`;
}

// Met la première lettre en majuscule
export function capitalize(str) {
  if (!str) return "";
  return str.charAt(0).toUpperCase() + str.slice(1);
}

// Initiales du nom
export function getInitials(prenom = "", nom = "") {
  return `${prenom?.[0] || ""}${nom?.[0] || ""}`.toUpperCase() || "?";
}

// Coupe un texte trop long
export function truncate(text, maxLength = 100) {
  if (!text) return "";
  if (text.length <= maxLength) return text;
  return text.slice(0, maxLength).trim() + "…";
}

// Nombre court (ex : 12K)
export function formatCompactNumber(num) {
  if (!num && num !== 0) return "";
  if (num >= 1000000) return `${(num / 1000000).toFixed(1)}M`;
  if (num >= 1000) return `${Math.floor(num / 1000)}K`;
  return num.toString();
}

// Construit une adresse avec des paramètres
export function buildUrl(path, params = {}) {
  const searchParams = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      searchParams.append(key, value);
    }
  });
  const query = searchParams.toString();
  return query ? `${path}?${query}` : path;
}

// Temps écoulé (ex : il y a 5 min)
export function timeAgo(date) {
  if (!date) return "";
  const d = new Date(date);
  const diff = Math.floor((Date.now() - d.getTime()) / 1000);

  if (diff < 60) return "à l'instant";
  if (diff < 3600) return `il y a ${Math.floor(diff / 60)} min`;
  if (diff < 86400) return `il y a ${Math.floor(diff / 3600)} h`;
  if (diff < 604800) return `il y a ${Math.floor(diff / 86400)} j`;
  return formatDate(date, { short: true });
}