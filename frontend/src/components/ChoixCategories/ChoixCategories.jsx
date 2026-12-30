import CategoryIcon from "../CategoryIcon/CategoryIcon";
import styles from "./ChoixCategories.module.css";

// Nombre maximal de catégories pour un événement (la principale comprise)
export const MAX_CATEGORIES = 3;

// Choix des catégories d'un événement : un clic ajoute ou retire (la première choisie sert de catégorie principale)
export default function ChoixCategories({ categories, choisies, onChange, max = MAX_CATEGORIES, children }) {
  const plein = choisies.length >= max;

  const basculer = (slug) => {
    if (choisies.includes(slug)) onChange(choisies.filter((s) => s !== slug));
    else if (!plein) onChange([...choisies, slug]);
  };

  return (
    <>
      <div className={styles.grille}>
        {categories.map((cat) => {
          const active = choisies.includes(cat.slug);
          return (
            <button
              key={cat.slug}
              type="button"
              onClick={() => basculer(cat.slug)}
              disabled={!active && plein}
              aria-pressed={active}
              className={`${styles.bouton} ${active ? styles.selected : ""}`}
            >
              <span className={styles.icone} style={{ color: cat.couleur }}>
                <CategoryIcon name={cat.icone} size={16} />
              </span>
              <span className={styles.nom}>{cat.nom}</span>
            </button>
          );
        })}
        {children}
      </div>
      <p className={styles.aide}>
        Choisissez jusqu'à {MAX_CATEGORIES} catégories.
        {plein && " Retirez-en une pour en choisir une autre."}
      </p>
    </>
  );
}
