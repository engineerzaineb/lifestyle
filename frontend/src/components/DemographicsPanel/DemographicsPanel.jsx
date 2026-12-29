import { useState } from "react";
import { Users, MapPin, Cake, UserRound } from "lucide-react";
import styles from "./DemographicsPanel.module.css";

// Profil du public : villes, tranches d'âge et genre
export default function DemographicsPanel({ data }) {
  const [vue, setVue] = useState("reservateurs");

  if (!data) {
    return (
      <div className={styles.card}>
        <p className={styles.empty}>Chargement du profil des participants…</p>
      </div>
    );
  }

  const profil = data[vue] || { total: 0, villes: [], ages: [], genres: [] };

  return (
    <div className={styles.card}>
      <div className={styles.header}>
        <h3 className={styles.title}>
          <Users size={16} /> Profil des participants
        </h3>
        <div className={styles.toggle}>
          <button
            type="button"
            className={`${styles.toggleBtn} ${vue === "reservateurs" ? styles.toggleActive : ""}`}
            onClick={() => setVue("reservateurs")}
          >
            Réservations
          </button>
          <button
            type="button"
            className={`${styles.toggleBtn} ${vue === "visiteurs" ? styles.toggleActive : ""}`}
            onClick={() => setVue("visiteurs")}
          >
            Visiteurs
          </button>
        </div>
      </div>

      <p className={styles.count}>
        {profil.total} {vue === "reservateurs" ? "personne(s) ayant réservé" : "visiteur(s) identifié(s)"}
      </p>

      {profil.total === 0 ? (
        <p className={styles.empty}>
          Aucune donnée pour l'instant. Les informations apparaîtront dès que des
          utilisateurs {vue === "reservateurs" ? "réserveront" : "consulteront"} vos événements.
        </p>
      ) : (
        <div className={styles.sections}>
          <DonutGroup icon={MapPin} titre="Villes" items={profil.villes} total={profil.total} />
          <DonutGroup icon={Cake} titre="Tranches d'âge" items={profil.ages} total={profil.total} />
          <DonutGroup icon={UserRound} titre="Genre" items={profil.genres} total={profil.total} />
        </div>
      )}
    </div>
  );
}

// Couleurs des parts (dans cet ordre) et gris pour « Autres » / « Non renseigné »
const COULEURS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"];
const GRIS = "#b4b4c4";
const estNeutre = (label) => /^Non renseign|^Autres$/.test(label);

// Cercle d'un critère avec sa légende (valeur et pourcentage)
function DonutGroup({ icon: Icon, titre, items, total }) {
  const [actif, setActif] = useState(null);
  if (!items || items.length === 0) return null;

  const R = 52;
  const EPAISSEUR = 14;
  const TAILLE = 2 * R + EPAISSEUR + 4;
  const C = 2 * Math.PI * R;
  const ecart = items.length > 1 ? 2 : 0;
  const pct = (v) => Math.round((v / total) * 100);

  const parts = items.map((it, i) => {
    const avant = items.slice(0, i);
    const depart = avant.reduce((somme, x) => somme + (x.value / total) * C, 0);
    const rang = avant.filter((x) => !estNeutre(x.label)).length;
    return { ...it, long: (it.value / total) * C, depart, couleur: estNeutre(it.label) ? GRIS : COULEURS[rang] };
  });
  const choisi = parts.find((p) => p.label === actif);

  return (
    <div className={styles.group}>
      <p className={styles.groupTitle}>
        <Icon size={13} /> {titre}
      </p>
      <div className={styles.donutWrap} style={{ width: TAILLE, height: TAILLE }}>
        <svg
          viewBox={`0 0 ${TAILLE} ${TAILLE}`}
          width={TAILLE}
          height={TAILLE}
          role="img"
          aria-label={`${titre} : ${parts.map((p) => `${p.label} ${pct(p.value)} %`).join(", ")}`}
        >
          <g transform={`rotate(-90 ${TAILLE / 2} ${TAILLE / 2})`}>
            {parts.map((p) => (
              <circle
                key={p.label}
                cx={TAILLE / 2}
                cy={TAILLE / 2}
                r={R}
                fill="none"
                stroke={p.couleur}
                strokeWidth={EPAISSEUR}
                strokeDasharray={`${Math.max(p.long - ecart, 0.5)} ${C}`}
                strokeDashoffset={-p.depart}
                opacity={actif && actif !== p.label ? 0.3 : 1}
                onMouseEnter={() => setActif(p.label)}
                onMouseLeave={() => setActif(null)}
              >
                <title>{`${p.label} : ${p.value} (${pct(p.value)} %)`}</title>
              </circle>
            ))}
          </g>
        </svg>
        <div className={styles.centre}>
          <span className={styles.centreValeur}>{choisi ? `${pct(choisi.value)} %` : total}</span>
          <span className={styles.centreLabel}>{choisi ? choisi.label : "personne(s)"}</span>
        </div>
      </div>
      <ul className={styles.legende}>
        {parts.map((p) => (
          <li
            key={p.label}
            className={`${styles.legendeLigne} ${actif === p.label ? styles.legendeActive : ""}`}
            onMouseEnter={() => setActif(p.label)}
            onMouseLeave={() => setActif(null)}
          >
            <span className={styles.pastille} style={{ background: p.couleur }} />
            <span className={styles.legendeLabel}>{p.label}</span>
            <span className={styles.legendeValeur}>{p.value} · {pct(p.value)} %</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
