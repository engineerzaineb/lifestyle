import { useState, useEffect, useMemo, useRef } from "react";
import {
  Search, Users, ShieldCheck, Star, Ban, CheckCircle,
  Mail, MapPin, Calendar, Ticket, X, UserCog, Filter, Package, History, Trash2,
} from "lucide-react";
import {
  fetchUsers, toggleUserActive, toggleUserOrganisateur, supprimerUser,
  fetchPacks, assignerPack, retirerPack, fetchJournal,
} from "../../services/adminService";
import { useToastContext } from "../../components/iu/Toast/toastContext";
import { useAuth } from "../../context/useAuth";
import { useSync } from "../../context/useSync";
import { useDebounce } from "../../hooks/useDebounce";
import styles from "./AdminUsers.module.css";

const FILTRES = [
  { key: "all", label: "Tous", params: {} },
  { key: "organisateurs", label: "Organisateurs", params: { is_organisateur: "true" } },
  { key: "admins", label: "Admins", params: { role: "admin" } },
  { key: "inactifs", label: "Désactivés", params: { is_active: "false" } },
  { key: "supprimes", label: "Supprimés", params: { supprimes: "true" } },
];

// Admin : gestion des utilisateurs
export default function AdminUsers() {
  const toast = useToastContext();
  const { signalerChangement } = useSync();
  const { user: currentUser } = useAuth();

  const [users, setUsers] = useState([]);
  const [query, setQuery] = useState("");
  const [activeFilter, setActiveFilter] = useState("all");
  const [selected, setSelected] = useState(null);
  const [processing, setProcessing] = useState(false);
  const [packs, setPacks] = useState([]);
  const [packChoisi, setPackChoisi] = useState("");
  const [historique, setHistorique] = useState(null);

  const debouncedQuery = useDebounce(query, 300);
  // Recherche déjà affichée : on charge tant que ce n'est pas celle demandée
  const [cleChargee, setCleChargee] = useState(null);
  const loading = cleChargee !== `${activeFilter}|${debouncedQuery}`;

  const toastRef = useRef(toast);
  useEffect(() => { toastRef.current = toast; }, [toast]);
useEffect(() => {
    let cancelled = false;
    const filtre = FILTRES.find((f) => f.key === activeFilter) || FILTRES[0];
    const cle = `${activeFilter}|${debouncedQuery}`;

    fetchUsers({ q: debouncedQuery, ...filtre.params })
      .then((data) => { if (!cancelled) setUsers(data); })
      .catch((err) => {
        if (cancelled) return;
        console.error("Erreur chargement utilisateurs:", err);
        toastRef.current.error("Impossible de charger les utilisateurs");
      })
      .finally(() => { if (!cancelled) setCleChargee(cle); });

    return () => { cancelled = true; };
  }, [debouncedQuery, activeFilter]);

  useEffect(() => {
    fetchPacks("true")
      .then(setPacks)
      .catch((err) => console.error("Erreur chargement packs:", err));
  }, []);

  const openUser = (u) => {
    setPackChoisi(u.abonnement?.pack?.id ? String(u.abonnement.pack.id) : "");
    setSelected(u);
    setHistorique(null);
    fetchJournal({ concerne: u.id })
      .then((data) => setHistorique(data.results || []))
      .catch(() => setHistorique([]));
  };

  const replaceUser = (updated) => {
    setUsers((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
    setSelected((prev) => (prev && prev.id === updated.id ? updated : prev));
    signalerChangement();
  };

  // Active ou désactive un compte
  const handleToggleActive = async (u) => {
    const action = u.is_active ? "désactiver" : "réactiver";
    if (!window.confirm(`Voulez-vous ${action} le compte de ${u.nom_complet} ?`)) return;

    setProcessing(true);
    try {
      const updated = await toggleUserActive(u.id);
      replaceUser(updated);
      toast.success(
        updated.is_active ? "Compte réactivé" : "Compte désactivé"
      );
    } catch (err) {
      console.error("Erreur toggle active:", err);
      toast.error(err.response?.data?.detail || "Action impossible");
    } finally {
      setProcessing(false);
    }
  };

  // Supprime le compte (données personnelles effacées, réservations et paiements gardés)
  const handleSupprimer = async (u) => {
    const motif = window.prompt(
      `Supprimer définitivement le compte de ${u.nom_complet} ?\n` +
      "Ses données personnelles seront effacées. Ses réservations passées et ses paiements restent, sans son nom.\n\n" +
      "Motif (facultatif, gardé dans le journal) :",
      ""
    );
    if (motif === null) return;

    setProcessing(true);
    try {
      const updated = await supprimerUser(u.id, motif.trim());
      replaceUser(updated);
      toast.success("Compte supprimé");
      // Recharge l'historique pour afficher la suppression et son motif
      fetchJournal({ concerne: u.id })
        .then((data) => setHistorique(data.results || []))
        .catch(() => {});
    } catch (err) {
      console.error("Erreur suppression compte:", err);
      toast.error(err.response?.data?.detail || "Suppression impossible");
    } finally {
      setProcessing(false);
    }
  };

  // Donne ou retire le statut d'organisateur
  const handleToggleOrganisateur = async (u) => {
    const action = u.is_organisateur
      ? "retirer le statut d'organisateur à"
      : "promouvoir organisateur";
    if (!window.confirm(`Voulez-vous ${action} ${u.nom_complet} ?`)) return;

    setProcessing(true);
    try {
      const updated = await toggleUserOrganisateur(u.id);
      replaceUser(updated);
      toast.success(
        updated.is_organisateur
          ? "Utilisateur promu organisateur"
          : "Statut d'organisateur retiré"
      );
    } catch (err) {
      console.error("Erreur toggle organisateur:", err);
      toast.error(err.response?.data?.detail || "Action impossible");
    } finally {
      setProcessing(false);
    }
  };

  // Attribue ou retire un pack
  const handleAssignerPack = async (u) => {
    setProcessing(true);
    try {
      const updated = packChoisi
        ? await assignerPack(u.id, Number(packChoisi))
        : await retirerPack(u.id);
      replaceUser(updated);
      toast.success(
        packChoisi ? "Pack attribué" : "Abonnement retiré (pack gratuit par défaut)"
      );
    } catch (err) {
      console.error("Erreur attribution pack:", err);
      toast.error(err.response?.data?.detail || "Action impossible");
    } finally {
      setProcessing(false);
    }
  };

  const formatDate = (d) =>
    d
      ? new Date(d).toLocaleDateString("fr-FR", {
          day: "numeric", month: "short", year: "numeric",
        })
      : "—";

  const getInitials = (u) =>
    `${(u.prenom || "")[0] || ""}${(u.nom || "")[0] || ""}`.toUpperCase() ||
    (u.email || "?")[0].toUpperCase();

  const counts = useMemo(() => ({
    total: users.length,
    organisateurs: users.filter((u) => u.is_organisateur).length,
    inactifs: users.filter((u) => !u.is_active && !u.est_supprime).length,
  }), [users]);

  return (
    <div>
      <div className={styles.header}>
        <h1 className={styles.title}>Gestion des utilisateurs</h1>
        <p className={styles.subtitle}>
          Consultez, filtrez et gérez les comptes de la plateforme
        </p>
      </div>

      <div className={styles.toolbar}>
        <div className={styles.searchWrap}>
          <Search size={16} className={styles.searchIcon} />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Rechercher par nom, email ou ville..."
            className={styles.searchInput}
          />
          {query && (
            <button onClick={() => setQuery("")} className={styles.searchClear}>
              <X size={14} />
            </button>
          )}
        </div>

        <div className={styles.filters}>
          <Filter size={14} className={styles.filterIcon} />
          {FILTRES.map((f) => (
            <button
              key={f.key}
              onClick={() => setActiveFilter(f.key)}
              className={`${styles.filterBtn} ${
                activeFilter === f.key ? styles.filterBtnActive : ""
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {!loading && (
        <div className={styles.countRow}>
          <span className={styles.countMain}>
            {counts.total} utilisateur{counts.total > 1 ? "s" : ""}
          </span>
          {counts.organisateurs > 0 && (
            <span className={styles.countChip}>
              <Star size={11} /> {counts.organisateurs} organisateur
              {counts.organisateurs > 1 ? "s" : ""}
            </span>
          )}
          {counts.inactifs > 0 && (
            <span className={`${styles.countChip} ${styles.countChipDanger}`}>
              <Ban size={11} /> {counts.inactifs} désactivé
              {counts.inactifs > 1 ? "s" : ""}
            </span>
          )}
        </div>
      )}

      {loading ? (
        <div className={styles.loading}>Chargement...</div>
      ) : users.length === 0 ? (
        <div className={styles.empty}>
          <Users size={38} />
          <p>Aucun utilisateur trouvé</p>
        </div>
      ) : (
        <div className={styles.list}>
          {users.map((u) => (
            <div
              key={u.id}
              className={`${styles.card} ${!u.is_active ? styles.cardInactive : ""}`}
            >
              <div className={styles.avatar}>{getInitials(u)}</div>

              <div className={styles.cardInfo}>
                <div className={styles.cardTop}>
                  <span className={styles.cardName}>{u.nom_complet}</span>
                  {u.role === "admin" && (
                    <span className={`${styles.badge} ${styles.badgeAdmin}`}>
                      <ShieldCheck size={10} /> Admin
                    </span>
                  )}
                  {u.is_organisateur && u.role !== "admin" && (
                    <span className={`${styles.badge} ${styles.badgeOrga}`}>
                      <Star size={10} /> Organisateur
                    </span>
                  )}
                  {u.abonnement && (
                    <span className={`${styles.badge} ${styles.badgePack}`}>
                      <Package size={10} /> {u.abonnement.pack.nom}
                    </span>
                  )}
                  {u.est_supprime ? (
                    <span className={`${styles.badge} ${styles.badgeInactive}`}>
                      <Trash2 size={10} /> Supprimé
                    </span>
                  ) : !u.is_active && (
                    <span className={`${styles.badge} ${styles.badgeInactive}`}>
                      <Ban size={10} /> Désactivé
                    </span>
                  )}
                  {u.demande_statut === "en_attente" && (
                    <span className={`${styles.badge} ${styles.badgePending}`}>
                      Demande en attente
                    </span>
                  )}
                </div>
                <div className={styles.cardMeta}>
                  <span><Mail size={12} /> {u.email}</span>
                  {u.ville && <span><MapPin size={12} /> {u.ville}</span>}
                  <span><Calendar size={12} /> Inscrit le {formatDate(u.created_at)}</span>
                </div>
              </div>

              <div className={styles.cardStats}>
                <div className={styles.stat}>
                  <span className={styles.statValue}>{u.nb_events}</span>
                  <span className={styles.statLabel}>events</span>
                </div>
                <div className={styles.stat}>
                  <span className={styles.statValue}>{u.nb_reservations}</span>
                  <span className={styles.statLabel}>résa</span>
                </div>
              </div>

              <button
                onClick={() => openUser(u)}
                className={styles.btnDetail}
              >
                <UserCog size={14} />
                Gérer
              </button>
            </div>
          ))}
        </div>
      )}

      {selected && (
        <div className={styles.modalOverlay} onClick={() => setSelected(null)}>
          <div className={styles.modal} onClick={(e) => e.stopPropagation()}>
            <div className={styles.modalHeader}>
              <h2>Gérer l'utilisateur</h2>
              <button
                onClick={() => setSelected(null)}
                className={styles.modalClose}
              >
                <X size={18} />
              </button>
            </div>

            <div className={styles.modalBody}>
              <div className={styles.detailTop}>
                <div className={styles.detailAvatar}>{getInitials(selected)}</div>
                <div>
                  <p className={styles.detailName}>{selected.nom_complet}</p>
                  <p className={styles.detailEmail}>{selected.email}</p>
                </div>
              </div>

              <div className={styles.detailGrid}>
                <div className={styles.detailRow}>
                  <span className={styles.detailLabel}>Rôle</span>
                  <span className={styles.detailValue}>
                    {selected.role === "admin" ? "Administrateur" : "Utilisateur"}
                  </span>
                </div>
                <div className={styles.detailRow}>
                  <span className={styles.detailLabel}>Organisateur</span>
                  <span className={styles.detailValue}>
                    {selected.is_organisateur ? "Oui" : "Non"}
                  </span>
                </div>
                <div className={styles.detailRow}>
                  <span className={styles.detailLabel}>Compte</span>
                  <span className={styles.detailValue}>
                    {selected.is_active ? "Actif" : "Désactivé"}
                  </span>
                </div>
                <div className={styles.detailRow}>
                  <span className={styles.detailLabel}>Téléphone</span>
                  <span className={styles.detailValue}>
                    {selected.telephone || "—"}
                  </span>
                </div>
                <div className={styles.detailRow}>
                  <span className={styles.detailLabel}>Ville</span>
                  <span className={styles.detailValue}>{selected.ville || "—"}</span>
                </div>
                <div className={styles.detailRow}>
                  <span className={styles.detailLabel}>Réservations</span>
                  <span className={styles.detailValue}>
                    <Ticket size={12} /> {selected.nb_reservations}
                  </span>
                </div>
              </div>

              {selected.is_organisateur && selected.role !== "admin" && (
                <div className={styles.packBox}>
                  <p className={styles.packTitle}>
                    <Package size={14} /> Pack organisateur
                  </p>
                  <p className={styles.packInfo}>
                    {selected.abonnement
                      ? `${selected.abonnement.pack.nom}${
                          selected.abonnement.date_fin
                            ? ` — jusqu'au ${formatDate(selected.abonnement.date_fin)}`
                            : ""
                        }${selected.abonnement.est_actif ? "" : " (expiré)"}`
                      : "Aucun abonnement : pack gratuit par défaut"}
                  </p>
                  <div className={styles.packRow}>
                    <select
                      value={packChoisi}
                      onChange={(e) => setPackChoisi(e.target.value)}
                      className={styles.packSelect}
                      disabled={processing}
                    >
                      <option value="">Aucun (pack gratuit par défaut)</option>
                      {packs.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.nom} — {Number(p.prix) === 0 ? "Gratuit" : `${Number(p.prix)} DT`}
                        </option>
                      ))}
                    </select>
                    <button
                      onClick={() => handleAssignerPack(selected)}
                      disabled={processing}
                      className={styles.btnPack}
                    >
                      {selected.abonnement && packChoisi === String(selected.abonnement.pack.id)
                        ? "Renouveler"
                        : "Appliquer"}
                    </button>
                  </div>
                </div>
              )}

              <div className={styles.historiqueBox}>
                <p className={styles.packTitle}>
                  <History size={14} /> Historique
                </p>
                {historique === null ? (
                  <p className={styles.packInfo}>Chargement...</p>
                ) : historique.length === 0 ? (
                  <p className={styles.packInfo}>Aucune action enregistrée pour ce compte.</p>
                ) : (
                  <ul className={styles.historiqueList}>
                    {historique.map((h) => (
                      <li key={h.id}>
                        <span className={styles.historiqueLabel}>
                          {h.type_label} · {h.action_label}
                          {h.cible_nom && ` : ${h.cible_nom}`}
                        </span>
                        <span className={styles.historiqueMeta}>
                          {new Date(h.created_at).toLocaleString("fr-FR", {
                            day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
                          })}
                          {h.acteur_nom && h.acteur_nom !== h.concerne_nom && ` · par ${h.acteur_nom}`}
                        </span>
                        {h.motif && <span className={styles.historiqueMotif}>Motif : {h.motif}</span>}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {selected.role === "admin" ? (
                <p className={styles.warnBox}>
                  Les comptes administrateurs ne peuvent pas être modifiés depuis
                  cette interface. Utilisez le panneau Django si nécessaire.
                </p>
              ) : selected.id === currentUser?.id ? (
                <p className={styles.warnBox}>
                  Vous ne pouvez pas modifier votre propre compte.
                </p>
              ) : selected.est_supprime ? (
                <p className={styles.warnBox}>
                  Ce compte a été supprimé : ses données personnelles ont été effacées.
                  Ses réservations passées et ses paiements sont gardés, sans son nom.
                </p>
              ) : (
                <div className={styles.actions}>
                  <button
                    onClick={() => handleToggleOrganisateur(selected)}
                    disabled={processing}
                    className={styles.btnOrga}
                  >
                    <Star size={15} />
                    {selected.is_organisateur
                      ? "Retirer le statut d'organisateur"
                      : "Promouvoir organisateur"}
                  </button>

                  <button
                    onClick={() => handleToggleActive(selected)}
                    disabled={processing}
                    className={
                      selected.is_active ? styles.btnDanger : styles.btnSuccess
                    }
                  >
                    {selected.is_active ? (
                      <><Ban size={15} /> Désactiver le compte</>
                    ) : (
                      <><CheckCircle size={15} /> Réactiver le compte</>
                    )}
                  </button>

                  <button
                    onClick={() => handleSupprimer(selected)}
                    disabled={processing}
                    className={styles.btnDelete}
                  >
                    <Trash2 size={15} /> Supprimer le compte
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
