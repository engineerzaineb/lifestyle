import { useState, useEffect, useMemo, useRef } from "react";
import { useSearchParams, Link } from "react-router-dom";
import { Calendar, Plus, Star } from "lucide-react";
import {
  fetchMyEvents,
  filterByStatusTab,
  countByStatus,
  calculateGlobalStats,
  searchEvents,
  sortOrganizerEvents,
  deleteMyEvent,
  duplicateEvent,
  cancelEvent,
  fetchMisesEnAvant,
  mettreEnAvant,
} from "../../services/organizerService";
import { useDebounce } from "../../hooks/useDebounce";
import { useToastContext } from "../../components/iu/Toast/ToastProvider";

import OrganizerHeader from "../../components/Organizer/OrganizerHeader/OrganizerHeader";
import OrganizerTabs from "../../components/Organizer/OrganizerTabs/OrganizerTabs";
import OrganizerEventsToolbar from "../../components/Organizer/OrganizerEventsToolbar/OrganizerEventsToolbar";
import OrganizerEventCard from "../../components/Organizer/OrganizerEventCard/OrganizerEventCard";

import styles from "./OrganizerEvents.module.css";
import { useSync } from "../../context/useSync";

// Page « Mes événements » de l'organisateur
export default function OrganizerEvents() {
  const [searchParams, setSearchParams] = useSearchParams();
  const toast = useToastContext();

  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState(searchParams.get("tab") || "all");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState("recent");
  const [view, setView] = useState("grid");

  const debouncedQuery = useDebounce(query, 300);
  const [misesEnAvant, setMisesEnAvant] = useState({ quota: null, actives: [] });

  const { version } = useSync();
  const dejaCharge = useRef(false);
  useEffect(() => {
    let cancelled = false;
    async function load() {
      if (!dejaCharge.current) setLoading(true);
      try {
        const data = await fetchMyEvents();
        if (!cancelled) { setEvents(data); dejaCharge.current = true; }
      } catch (err) {
        toast.error("Impossible de charger vos événements");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    fetchMisesEnAvant()
      .then((data) => { if (!cancelled) setMisesEnAvant(data); })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [toast, version]);

  useEffect(() => {
    const params = new URLSearchParams();
    if (tab !== "all") params.set("tab", tab);
    setSearchParams(params, { replace: true });
  }, [tab, setSearchParams]);

  const filteredEvents = useMemo(() => {
    let result = filterByStatusTab(events, tab);
    result = searchEvents(result, debouncedQuery);
    result = sortOrganizerEvents(result, sort);
    // Ajoute la date de fin de la mise en avant aux événements à la une
    const fins = Object.fromEntries(misesEnAvant.actives.map((m) => [m.event_id, m.fin]));
    return result.map((e) => (fins[e.id] ? { ...e, a_la_une_jusqu_au: fins[e.id] } : e));
  }, [events, tab, debouncedQuery, sort, misesEnAvant]);

  const stats = useMemo(() => calculateGlobalStats(events), [events]);
  const counts = useMemo(() => countByStatus(events), [events]);

  // Action sur un événement (modifier, dupliquer, annuler, supprimer)
  const handleAction = async (action, event) => {
    if (action === "delete") {
      if (!confirm(`Supprimer "${event.titre}" ? Cette action est irréversible.`)) return;
      try {
        await deleteMyEvent(event.id);
        setEvents((prev) => prev.filter((e) => e.id !== event.id));
        toast.success("Événement supprimé");
      } catch (err) {
        toast.error("Erreur lors de la suppression");
      }
    } else if (action === "duplicate") {
      try {
        await duplicateEvent(event.id);
        toast.success(`"${event.titre}" dupliqué en brouillon`);
        const data = await fetchMyEvents();
        setEvents(data);
      } catch (err) {
        toast.error("Erreur lors de la duplication");
      }
    } else if (action === "cancel") {
      if (!confirm(`Annuler l'événement "${event.titre}" ?`)) return;
      try {
        await cancelEvent(event.id);
        setEvents((prev) =>
          prev.map((e) => (e.id === event.id ? { ...e, statut: "annule" } : e))
        );
        toast.success("Événement annulé");
      } catch (err) {
        toast.error("Erreur lors de l'annulation");
      }
    } else if (action === "highlight") {
      const quota = misesEnAvant.quota;
      if (quota && quota.limite > 0 && !confirm(
        `Mettre "${event.titre}" à la une pendant 7 jours ?\n` +
        `Il vous reste ${quota.restantes} mise(s) en avant sur ${quota.limite} ce mois-ci.`
      )) return;
      try {
        const data = await mettreEnAvant(event.id);
        setMisesEnAvant((prev) => ({
          quota: data.quota,
          actives: [...prev.actives, { event_id: event.id, fin: data.fin }],
        }));
        toast.success(data.detail);
      } catch (err) {
        toast.error(err.response?.data?.detail || "Mise en avant impossible");
      }
    } else if (action === "publish") {
      toast.info("Fonctionnalité bientôt disponible");
    } else if (action === "stats") {
      toast.info("Page statistiques bientôt disponible");
    }
  };

  return (
    <div className={styles.page}>
      <OrganizerHeader stats={stats} />

      <div className={styles.main}>
        {misesEnAvant.quota?.limite > 0 && (
          <p className={styles.quotaUne}>
            <Star size={14} />
            Mises en avant : <strong>{misesEnAvant.quota.restantes}</strong> restante(s) sur{" "}
            {misesEnAvant.quota.limite} ce mois-ci (pack {misesEnAvant.quota.pack}). Chacune dure 7 jours.
          </p>
        )}

        <OrganizerTabs currentTab={tab} counts={counts} onChange={setTab} />

        <OrganizerEventsToolbar
          query={query}
          onQueryChange={setQuery}
          sort={sort}
          onSortChange={setSort}
          view={view}
          onViewChange={setView}
        />

        {loading ? (
          <SkeletonGrid view={view} />
        ) : filteredEvents.length === 0 ? (
          <EmptyState tab={tab} query={debouncedQuery} />
        ) : (
          <div className={view === "grid" ? styles.grid : styles.list}>
            {filteredEvents.map((event) => (
              <OrganizerEventCard
                key={event.id}
                event={event}
                view={view}
                onAction={handleAction}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

// Message quand il n'y a aucun événement
function EmptyState({ tab, query }) {
  const isFiltered = tab !== "all" || query;

  return (
    <div className={styles.empty}>
      <div className={styles.emptyIcon}>
        <Calendar size={28} />
      </div>
      <h2 className={styles.emptyTitle}>
        {isFiltered ? "Aucun événement trouvé" : "Aucun événement pour l'instant"}
      </h2>
      <p className={styles.emptyDesc}>
        {isFiltered
          ? "Essayez d'ajuster vos filtres ou de réinitialiser la recherche."
          : "Créez votre premier événement et commencez à toucher la communauté Eventu."}
      </p>
      {!isFiltered && (
        <Link to="/organizer/create" className={styles.emptyBtn}>
          <Plus size={14} />
          Créer un événement
        </Link>
      )}
    </div>
  );
}

// Cartes de chargement
function SkeletonGrid({ view }) {
  const count = 6;

  if (view === "list") {
    return (
      <div className={styles.list}>
        {Array.from({ length: count }, (_, i) => (
          <div key={i} className={styles.skeleton} style={{ height: 110 }} />
        ))}
      </div>
    );
  }

  return (
    <div className={styles.grid}>
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className={styles.skeleton}>
          <div className={styles.skeletonCover} />
          <div className={styles.skeletonBody}>
            <div className={`${styles.skeletonLine} ${styles.w90}`} />
            <div className={`${styles.skeletonLine} ${styles.w40}`} />
            <div className={`${styles.skeletonLine} ${styles.w70}`} style={{ marginTop: 12 }} />
          </div>
        </div>
      ))}
    </div>
  );
}