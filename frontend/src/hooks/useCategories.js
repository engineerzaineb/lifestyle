import { useEffect, useState } from "react";
import { fetchCategories } from "../services/eventService";
import { CATEGORIES } from "../utils/constants";

// Liste de secours si le serveur ne répond pas
const SECOURS = Object.entries(CATEGORIES).map(([slug, c]) => ({
  slug, nom: c.nom, icone: c.emoji, couleur: c.color,
}));

// Catégories validées par l'administrateur (venant de la base)
export function useCategories() {
  const [categories, setCategories] = useState(SECOURS);

  useEffect(() => {
    let actif = true;
    fetchCategories()
      .then((liste) => {
        if (actif && Array.isArray(liste) && liste.length > 0) setCategories(liste);
      })
      .catch(() => {});
    return () => { actif = false; };
  }, []);

  return categories;
}
