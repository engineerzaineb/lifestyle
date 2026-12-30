import { useState, useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { Search } from "lucide-react";
import { fetchSuggestions } from "../../services/eventService";
import styles from "./NavSearch.module.css";

const SANS_SUGGESTION = { events: [], categories: [] };

// Barre de recherche de la navigation, avec suggestions
export default function NavSearch() {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const [sugg, setSugg] = useState({ events: [], categories: [] });
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    if (q.trim().length < 2) return;
    const t = setTimeout(() => {
      fetchSuggestions(q)
        .then((data) => {
          setSugg(data);
          setOpen(true);
        })
        .catch(() => { });
    }, 250);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    function onClickOutside(e) {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    }
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  // Moins de 2 lettres : aucune suggestion
  const suggestions = q.trim().length < 2 ? SANS_SUGGESTION : sugg;

  const lancerRecherche = () => {
    const terme = q.trim();
    if (!terme) return;
    setOpen(false);
    navigate(`/discover?q=${encodeURIComponent(terme)}`);
  };

  // Entrée : lance la recherche, Échap : ferme les suggestions
  const onKeyDown = (e) => {
    if (e.key === "Enter") lancerRecherche();
    if (e.key === "Escape") setOpen(false);
  };

  const allerEvent = (id) => {
    setOpen(false);
    setQ("");
    navigate(`/event/${id}`);
  };

  const allerCategorie = (slug) => {
    setOpen(false);
    setQ("");
    navigate(`/discover?categorie=${encodeURIComponent(slug)}`);
  };

  const aDesSuggestions = suggestions.events.length > 0 || suggestions.categories.length > 0;

  return (
    <div className={styles.wrapper} ref={ref}>
      <div className={styles.inputWrap}>
        <input
          type="text"
          className={styles.input}
          placeholder="Rechercher un événement…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={onKeyDown}
          onFocus={() => { if (aDesSuggestions) setOpen(true); }}
          aria-label="Rechercher"
        />
        <button
          className={styles.searchBtn}
          onClick={lancerRecherche}
          aria-label="Lancer la recherche"
        >
          <Search size={16} />
        </button>
      </div>

      {open && aDesSuggestions && (
        <div className={styles.panel}>
          {suggestions.categories.length > 0 && (
            <div className={styles.group}>
              <p className={styles.groupTitle}>Catégories</p>
              {suggestions.categories.map((c) => (
                <button key={`c-${c.id}`} className={styles.item} onClick={() => allerCategorie(c.slug)}>
                  {c.nom}
                </button>
              ))}
            </div>
          )}
          {suggestions.events.length > 0 && (
            <div className={styles.group}>
              <p className={styles.groupTitle}>Événements</p>
              {suggestions.events.map((ev) => (
                <button key={`e-${ev.id}`} className={styles.item} onClick={() => allerEvent(ev.id)}>
                  {ev.titre}
                </button>
              ))}
            </div>
          )}
          <button className={styles.seeAll} onClick={lancerRecherche}>
            Voir tous les résultats pour « {q.trim()} »
          </button>
        </div>
      )}
    </div>
  );
}