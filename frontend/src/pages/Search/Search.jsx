import { useState, useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import { Sparkles, MapPin } from "lucide-react";
import { fetchEvents, fetchRecommendations } from "../../services/eventService";
import {
  getDefaultFilters,
  parseFiltersFromUrl,
  buildUrlFromFilters,
  buildApiParamsFromFilters,
  hasActiveFilters,
} from "../../services/searchService";
import { useDebounce } from "../../hooks/useDebounce";
import { useAuth } from "../../context/useAuth";

import SearchHero from "../../components/search/SearchHero/SearchHero";
import SearchFilters from "../../components/search/SearchFilters/SearchFilters";
import SearchSortBar from "../../components/search/SearchSortBar/SearchSortBar";
import EventsGrid from "../../components/EventsGrid/EventsGrid";

import styles from "./Search.module.css";

// Page de recherche : résultats, filtres et tri
export default function Search() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { isAuthenticated } = useAuth();

  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filters, setFilters] = useState(() => parseFiltersFromUrl(searchParams));
  const [sort, setSort] = useState(searchParams.get("sort") || "relevance");
  const [isPersonalized, setIsPersonalized] = useState(false);
  // Ville sans événement : la ville la plus proche proposée par le serveur
  const [villeProche, setVilleProche] = useState(null);

  const debouncedFilters = useDebounce(filters, 200);

  useEffect(() => {
    let cancelled = false;

    async function loadEvents() {
      setLoading(true);
      try {
        let data;

        const noFiltersNoSort = !hasActiveFilters(debouncedFilters) && sort === "relevance";

        if (noFiltersNoSort && isAuthenticated) {
          data = await fetchRecommendations();
          if (!cancelled) setIsPersonalized(true);
        } else {
          const params = buildApiParamsFromFilters(debouncedFilters, sort);
          data = await fetchEvents(params);
          if (!cancelled) setIsPersonalized(false);
        }

        if (!cancelled) {
          setResults(data.results || []);
          setVilleProche(data.ville_proche || null);
        }
      } catch (err) {
        console.error("Erreur Search:", err);
        if (!cancelled) setResults([]);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadEvents();
    return () => {
      cancelled = true;
    };
  }, [debouncedFilters, sort, isAuthenticated]);

  useEffect(() => {
    const params = buildUrlFromFilters(debouncedFilters, sort);
    setSearchParams(params, { replace: true });
  }, [debouncedFilters, sort, setSearchParams]);

  // Remet les filtres par défaut
  const handleReset = () => {
    setFilters(getDefaultFilters());
    setSort("relevance");
  };

  // Retire un filtre
  const handleRemoveFilter = (field, value) => {
    if (field === "categorie_slugs" && value) {
      setFilters({
        ...filters,
        categorie_slugs: filters.categorie_slugs.filter((s) => s !== value),
      });
      return;
    }
    if (field === "villes" && value) {
      setFilters({
        ...filters,
        villes: filters.villes.filter((v) => v !== value),
      });
      return;
    }
    if (field === "publics" && value) {
      setFilters({
        ...filters,
        publics: filters.publics.filter((p) => p !== value),
      });
      return;
    }
    if (field === "prix") {
      setFilters((prev) => ({ ...prev, prix_min: 0, prix_max: 500 }));
      return;
    }
    setFilters((prev) => ({ ...prev, [field]: field === "bon_plan" ? false : "" }));
  };

  return (
    <div className={styles.page}>
      <SearchHero
        query={filters.q}
        onQueryChange={(q) => setFilters((prev) => ({ ...prev, q }))}
        resultsCount={results.length}
      />

      <div className={styles.main}>
        <SearchFilters
          filters={filters}
          onChange={setFilters}
          onReset={handleReset}
        />

        <div className={styles.content}>
          {isPersonalized && !loading && results.length > 0 && (
            <div className={styles.personalizedBanner}>
              <Sparkles size={16} />
              <p>
                <strong>Sélection personnalisée</strong> — basée sur vos centres d'intérêt et votre localisation.
                Appliquez des filtres ou un tri pour affiner.
              </p>
            </div>
          )}

          {villeProche && !loading && (
            <div className={styles.personalizedBanner}>
              <MapPin size={16} />
              <p>
                Aucun événement à <strong>{villeProche.demandee}</strong> pour le moment. Voici les événements
                à <strong>{villeProche.proposee}</strong>, la ville la plus proche
                (environ {villeProche.distance_km} km).
              </p>
            </div>
          )}

          <SearchSortBar
            count={results.length}
            filters={filters}
            sort={sort}
            onSortChange={setSort}
            onRemoveFilter={handleRemoveFilter}
            onReset={handleReset}
          />

          <EventsGrid
            events={results}
            loading={loading}
            skeletonCount={6}
            emptyTitle="Aucun résultat"
            emptyMessage="Essayez d'autres mots-clés ou ajustez les filtres."
            emptyActionLabel="Réinitialiser les filtres"
            emptyActionTo={null}
            onEmptyAction={hasActiveFilters(filters) ? handleReset : null}
          />
        </div>
      </div>
    </div>
  );
}