import { CheckCircle2 } from "lucide-react";
import { getInitials } from "../../../utils/formatters";
import styles from "./EventOrganizer.module.css";

// Organisateur de l'événement (nom de l'organisation, logo, événements publiés)
export default function EventOrganizer({ organisateur }) {
  if (!organisateur || typeof organisateur !== "object") return null;

  const mots = (organisateur.nom || "").split(" ");
  const initiales = getInitials(mots[0], mots[1]);

  return (
    <section className={styles.section}>
      <h2 className={styles.title}>
        <em className={styles.titleEm}>Organisateur</em>
      </h2>
      <div className={styles.card}>
        <div className={styles.avatar}>
          {organisateur.logo
            ? <img src={organisateur.logo} alt="" className={styles.logo} />
            : initiales}
        </div>
        <div className={styles.info}>
          <p className={styles.name}>
            {organisateur.nom}
            {organisateur.verifie && (
              <span className={styles.verified} title="Organisateur vérifié">
                <CheckCircle2 size={14} fill="currentColor" color="white" />
              </span>
            )}
          </p>
          <p className={styles.stats}>
            <strong>{organisateur.events_count}</strong>{" "}
            {organisateur.events_count > 1 ? "événements publiés" : "événement publié"}
          </p>
        </div>
      </div>
    </section>
  );
}
