import { useState, useEffect, useRef } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bell, Check } from "lucide-react";
import { useSync } from "../../context/useSync";
import styles from "./NotifBell.module.css";

// Cloche des notifications
export default function NotifBell() {
  const navigate = useNavigate();
  const { notifs, nonVues, nonLues, estLue, voirTout, marquerUneLue, toutLire } = useSync();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    function onClickOutside(e) {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    }
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  // Ouvre une notification et la marque comme lue
  const handleClick = (notif) => {
    marquerUneLue(notif);
    setOpen(false);
    if (notif.lien) navigate(notif.lien);
  };

  // Marque toutes les notifications comme lues
  const handleToutLu = () => toutLire(notifs[0]?.id);

  // Ouvre ou ferme la liste des notifications
  const toggleMenu = () => {
    const willOpen = !open;
    setOpen(willOpen);
    if (willOpen && nonVues > 0) voirTout();
  };

  const formatDate = (str) => new Date(str).toLocaleDateString("fr-FR", {
    day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
  });

  return (
    <div className={styles.wrapper} ref={ref}>
      <button className={styles.bellBtn} onClick={toggleMenu} aria-label="Notifications">
        <Bell size={15} />
        {nonVues > 0 && <span className={styles.badge}>{nonVues > 99 ? "99+" : nonVues}</span>}
      </button>

      {open && (
        <div className={styles.menu}>
          <div className={styles.header}>
            <span>Notifications</span>
            {nonLues > 0 && (
              <button className={styles.toutLu} onClick={handleToutLu}>
                <Check size={13} /> Tout marquer comme lu
              </button>
            )}
          </div>

          {notifs.length === 0 ? (
            <p className={styles.empty}>Aucune notification</p>
          ) : (
            <div className={styles.list}>
              {notifs.map((n) => (
                <button
                  key={n.id}
                  className={`${styles.item} ${estLue(n) ? "" : styles.itemNonLue}`}
                  onClick={() => handleClick(n)}
                >
                  {!estLue(n) && <span className={styles.dot} />}
                  <div className={styles.itemContent}>
                    <p className={styles.itemTitre}>{n.titre}</p>
                    <p className={styles.itemDate}>{formatDate(n.created_at)}</p>
                  </div>
                </button>
              ))}
            </div>
          )}

          <Link to="/notifications" className={styles.voirTout} onClick={() => setOpen(false)}>
            Voir toutes les notifications
          </Link>
        </div>
      )}
    </div>
  );
}