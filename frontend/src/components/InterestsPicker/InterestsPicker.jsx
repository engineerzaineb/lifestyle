import { useState, useEffect } from "react";
import { X, Plus, Tag } from "lucide-react";
import * as LucideIcons from "lucide-react";
import { fetchInterets } from "../../services/interetService";
import styles from "./InterestsPicker.module.css";

// Affiche l'icône Lucide dont le NOM est stocké en base (ex. "Palette", "Film").
// Si le nom ne correspond à aucune icône, on affiche une icône générique (Tag).
function CategoryIcon({ name, size = 16 }) {
  const Ico = (name && LucideIcons[name]) || Tag;
  return <Ico size={size} />;
}


export default function InterestsPicker({
  selectedIds = [],
  customInterets = [],
  onChange,
}) {
  const [interets, setInterets] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const [customInput, setCustomInput] = useState("");

  // Charge les intérêts officiels au montage
  useEffect(() => {
    fetchInterets()
      .then((data) => {
        setInterets(data);
        setIsLoading(false);
      })
      .catch((err) => {
        console.error("Erreur chargement intérêts :", err);
        setError("Impossible de charger les centres d'intérêt");
        setIsLoading(false);
      });
  }, []);

  // Toggle d'un intérêt officiel
  const toggleInteret = (id) => {
    const newSelectedIds = selectedIds.includes(id)
      ? selectedIds.filter((i) => i !== id)
      : [...selectedIds, id];

    onChange({ selectedIds: newSelectedIds, customInterets });
  };

  // Ajouter un intérêt personnalisé
  const addCustomInteret = () => {
    const trimmed = customInput.trim();
    if (!trimmed) return;
    if (customInterets.includes(trimmed)) return;
    if (customInterets.length >= 5) return;

    onChange({
      selectedIds,
      customInterets: [...customInterets, trimmed],
    });
    setCustomInput("");
  };

  // Supprimer un intérêt personnalisé
  const removeCustomInteret = (nom) => {
    onChange({
      selectedIds,
      customInterets: customInterets.filter((c) => c !== nom),
    });
  };

  // Submit du champ custom à l'appui sur Entrée
  const handleCustomKeyDown = (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      addCustomInteret();
    }
  };

  const totalSelected = selectedIds.length + customInterets.length;

  // Regroupe les centres d'intérêt par catégorie (ordre déjà trié par le serveur)
  const groupes = [];
  for (const interet of interets) {
    const cat = interet.categorie || { id: 0, nom: "Autres", icone: null };
    let groupe = groupes.find((g) => g.categorie.id === cat.id);
    if (!groupe) {
      groupe = { categorie: cat, interets: [] };
      groupes.push(groupe);
    }
    groupe.interets.push(interet);
  }

  if (isLoading) {
    return <div className={styles.loading}>Chargement des centres d'intérêt...</div>;
  }

  if (error) {
    return <div className={styles.error}>{error}</div>;
  }

  return (
    <div className={styles.container}>
      {/* Compteur */}
      <div className={styles.counter}>
        <span className={styles.counterText}>Sélectionnés</span>
        <span className={styles.counterValue}>
          {totalSelected} {totalSelected > 1 ? "intérêts" : "intérêt"}
        </span>
      </div>

      {/* Centres d'intérêt officiels, regroupés par catégorie */}
      {groupes.map(({ categorie, interets: liste }) => (
        <div key={categorie.id} className={styles.groupe}>
          <p className={styles.groupeTitre}>
            <span className={styles.chipIcon}><CategoryIcon name={categorie.icone} /></span>
            {categorie.nom}
          </p>
          <div className={styles.grid}>
            {liste.map((interet) => {
              const isSelected = selectedIds.includes(interet.id);
              return (
                <button
                  key={interet.id}
                  type="button"
                  onClick={() => toggleInteret(interet.id)}
                  className={`${styles.chip} ${isSelected ? styles.selected : ""}`}
                >
                  <span className={styles.chipLabel}>{interet.nom}</span>
                </button>
              );
            })}
          </div>
        </div>
      ))}

      {/* Section "Ajouter un autre intérêt" */}
      <div className={styles.customSection}>
        <p className={styles.customTitle}>
          Vous avez d'autres centres d'intérêt ?
        </p>
        <div className={styles.customInputWrapper}>
          <input
            type="text"
            value={customInput}
            onChange={(e) => setCustomInput(e.target.value)}
            onKeyDown={handleCustomKeyDown}
            placeholder="Ex: Surf, Calligraphie arabe..."
            maxLength={40}
            className={styles.customInput}
          />
          <button
            type="button"
            onClick={addCustomInteret}
            disabled={!customInput.trim() || customInterets.length >= 5}
            className={styles.customBtn}
          >
            <Plus size={14} style={{ verticalAlign: "middle", marginRight: 4 }} />
            Ajouter
          </button>
        </div>

        {/* Liste des intérêts custom */}
        {customInterets.length > 0 && (
          <div className={styles.customList}>
            {customInterets.map((nom) => (
              <span key={nom} className={styles.customChip}>
                {nom}
                <button
                  type="button"
                  onClick={() => removeCustomInteret(nom)}
                  className={styles.customChipRemove}
                  aria-label={`Retirer ${nom}`}
                >
                  <X size={10} strokeWidth={3} />
                </button>
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}