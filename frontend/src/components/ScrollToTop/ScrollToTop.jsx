import { useEffect, useState } from "react";
import { ArrowUp } from "lucide-react";
import styles from "./ScrollToTop.module.css";

// Bouton flottant qui remonte en haut de la page (visible après un défilement)
export default function ScrollToTop() {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const surDefilement = () => setVisible(window.scrollY > 400);
    window.addEventListener("scroll", surDefilement, { passive: true });
    return () => window.removeEventListener("scroll", surDefilement);
  }, []);

  // Remonte en douceur (directement si l'utilisateur a réduit les animations)
  const remonter = () => {
    const reduit = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: reduit ? "auto" : "smooth" });
  };

  return (
    <button
      type="button"
      onClick={remonter}
      className={`${styles.bouton} ${visible ? styles.visible : ""}`}
      aria-label="Remonter en haut de la page"
      title="Remonter en haut"
      tabIndex={visible ? 0 : -1}
    >
      <ArrowUp size={20} />
    </button>
  );
}
