import { X } from "lucide-react";
import {
  SORT_OPTIONS, PUBLIC_OPTIONS, PRIX_MIN_DEFAULT, PRIX_MAX_DEFAULT,
} from "../../../services/searchService";
import { CATEGORIES } from "../../../utils/constants";
import styles from "./SearchSortBar.module.css";

// Barre de tri et filtres actifs
export default function SearchSortBar({
  count,
  filters,
  sort,
  onSortChange,
  onRemoveFilter,
  onReset,
}) {
  const chips = buildActiveChips(filters);

  return (
    <>
      <div className={styles.bar}>
        <p className={styles.count}>
          <strong>{count}</strong>
          résultat{count !== 1 ? "s" : ""}
        </p>

        <div className={styles.sortWrapper}>
          <span className={styles.sortLabel}>Trier par :</span>
          <select
            value={sort}
            onChange={(e) => onSortChange(e.target.value)}
            className={styles.sortSelect}
          >
            {SORT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {chips.length > 0 && (
        <div className={styles.activeChips}>
          {chips.map((chip) => (
            <span key={`${chip.field}-${chip.value || ""}`} className={styles.chip}>
              {chip.label}
              <button
                type="button"
                onClick={() => onRemoveFilter(chip.field, chip.value)}
                className={styles.chipClose}
                aria-label={`Retirer ${chip.label}`}
              >
                <X size={11} />
              </button>
            </span>
          ))}
          {onReset && chips.length > 1 && (
            <button type="button" onClick={onReset} className={styles.clearAll}>
              Tout effacer
            </button>
          )}
        </div>
      )}
    </>
  );
}

// Liste des filtres actifs (un filtre = une puce, comme le compteur « Filtres »)
function buildActiveChips(filters) {
  const chips = [];

  if (filters.q) chips.push({ field: "q", label: `« ${filters.q} »` });

  (filters.categorie_slugs || []).forEach((slug) => {
    const cat = CATEGORIES[slug];
    chips.push({ field: "categorie_slugs", value: slug, label: cat ? cat.nom : slug });
  });

  (filters.villes || []).forEach((ville) => {
    chips.push({ field: "villes", value: ville, label: ville });
  });

  (filters.publics || []).forEach((p) => {
    const option = PUBLIC_OPTIONS.find((o) => o.value === p);
    chips.push({ field: "publics", value: p, label: option ? option.label : p });
  });

  if (filters.bon_plan) chips.push({ field: "bon_plan", label: "Bons plans" });

  if (filters.prix_min !== PRIX_MIN_DEFAULT || filters.prix_max !== PRIX_MAX_DEFAULT) {
    chips.push({ field: "prix", label: `${filters.prix_min} - ${filters.prix_max} DT` });
  }

  if (filters.date) {
    const labels = { today: "Aujourd'hui", weekend: "Ce week-end", month: "Ce mois-ci" };
    chips.push({ field: "date", label: labels[filters.date] || filters.date });
  }

  if (filters.date_exacte) chips.push({ field: "date_exacte", label: filters.date_exacte });

  if (filters.tag) chips.push({ field: "tag", label: `#${filters.tag}` });

  return chips;
}
