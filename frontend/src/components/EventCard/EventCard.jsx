import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Calendar, MapPin, Users, Heart, Zap, Flame, ArrowRight,
  Music, Utensils, Theater, Trophy, BookOpen, Palette,
  Sparkles, Award, Drama, Film, Moon, Star,
} from "lucide-react";
import styles from "./EventCard.module.css";
import { toggleFavori } from "../../services/favoriService";
import { useAuth } from "../../context/useAuth";

const CATEGORY_MAP = {
  musique: { icon: Music, color: "#EC4899" },
  food: { icon: Utensils, color: "#F97316" },
  spectacle: { icon: Theater, color: "#A855F7" },
  sport: { icon: Trophy, color: "#06B6D4" },
  culture: { icon: BookOpen, color: "#4F46E5" },
  art: { icon: Palette, color: "#84CC16" },
  "bien-etre": { icon: Sparkles, color: "#16A34A" },
  tech: { icon: Award, color: "#0891B2" },
  theatre: { icon: Drama, color: "#A855F7" },
  famille: { icon: Users, color: "#F59E0B" },
  cinema: { icon: Film, color: "#6366F1" },
  nightlife: { icon: Moon, color: "#7C3AED" },
};

// Carte d'un événement (image, catégorie, prix, favori)
export default function EventCard({
  event,
  variant = "default",
  showLikeButton = true,
  onUnfavorite,
}) {
  const [liked, setLiked] = useState(event.is_favori || false);

  const cat = event.categorie ? CATEGORY_MAP[event.categorie.slug] : null;
  const CatIcon = cat?.icon || Sparkles;
  const catColor = cat?.color || event.categorie?.couleur || "#4F46E5";

  const dateObj = event.date_evenement ? new Date(event.date_evenement) : null;
  const dateFormatted = dateObj
    ? dateObj.toLocaleDateString("fr-FR", {
        weekday: variant === "compact" ? undefined : "short",
        day: "numeric",
        month: "short",
        hour: variant === "compact" ? undefined : "2-digit",
        minute: variant === "compact" ? undefined : "2-digit",
      })
    : "Date à venir";

  // L'API envoie le prix en texte (« 0.00 ») : on le convertit en nombre
  const isFree = event.prix_min != null && Number(event.prix_min) === 0;
  const priceLabel = isFree ? "Gratuit" : event.prix_min != null ? formatPrix(event.prix_min) : "—";

  const { isAuthenticated } = useAuth();

  // Ajoute ou retire l'événement des favoris
  const handleLike = async (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (!isAuthenticated) return;

    const previous = liked;
    setLiked(!previous);
    try {
      await toggleFavori(event.id, previous);
      if (previous && onUnfavorite) onUnfavorite(event.id);
    } catch {
      setLiked(previous);
    }
  };

  if (variant === "compact") {
    return (
      <Link
        to={`/event/${event.id}`}
        className={`${styles.card} ${styles.cardCompact}`}
      >
        <div
          className={styles.compactIcon}
          style={{ background: `linear-gradient(135deg, ${catColor}, ${catColor}AA)` }}
        >
          <CatIcon size={20} />
        </div>
        <div className={styles.compactBody}>
          <p className={styles.compactTitle}>{event.titre}</p>
          <p className={styles.compactMeta}>
            {dateFormatted} · {priceLabel}
          </p>
        </div>
      </Link>
    );
  }

  if (variant === "horizontal") {
    return (
      <Link
        to={`/event/${event.id}`}
        className={`${styles.card} ${styles.cardHorizontal}`}
      >
        <Cover event={event} CatIcon={CatIcon} catColor={catColor} liked={liked} onLike={handleLike} showLikeButton={showLikeButton} isFree={isFree} />

        <div className={styles.content}>
          <CategoryBadge categorie={event.categorie} CatIcon={CatIcon} catColor={catColor} />

          <h3 className={styles.title}>{event.titre}</h3>

          {event.description && (
            <p className={styles.description}>{event.description}</p>
          )}

          <div className={styles.meta}>
            <span className={styles.metaItem}>
              <Calendar size={11} />
              {dateFormatted}
            </span>
            <span className={styles.metaItem}>
              <MapPin size={11} />
              {event.lieu}, {event.ville}
            </span>
            {event.capacite_totale && (
              <span className={styles.metaItem}>
                <Users size={11} />
                {event.capacite_totale} places
              </span>
            )}
          </div>

          <div className={styles.footer}>
            <PriceDisplay event={event} priceLabel={priceLabel} />
            <button className={styles.detailBtn}>
              Voir détail <ArrowRight size={12} />
            </button>
          </div>
        </div>
      </Link>
    );
  }

  return (
    <Link to={`/event/${event.id}`} className={styles.card}>
      <Cover event={event} CatIcon={CatIcon} catColor={catColor} liked={liked} onLike={handleLike} showLikeButton={showLikeButton} isFree={isFree} />

      <div className={styles.content}>
        <CategoryBadge categorie={event.categorie} CatIcon={CatIcon} catColor={catColor} />

        <h3 className={styles.title}>{event.titre}</h3>

        <div className={styles.meta}>
          <span className={styles.metaItem}>
            <Calendar size={11} />
            {dateFormatted}
          </span>
          <span className={styles.metaItem}>
            <MapPin size={11} />
            {event.ville}
          </span>
        </div>

        <div className={styles.footer}>
          <PriceDisplay event={event} priceLabel={priceLabel} />
          <ArrowRight size={14} className={styles.arrow} />
        </div>
      </div>
    </Link>
  );
}

// Image de couverture de la carte
function Cover({ event, CatIcon, catColor, liked, onLike, showLikeButton, isFree }) {
  return (
    <div
      className={styles.cover}
      style={{
        background: `linear-gradient(135deg, ${catColor}, ${catColor}AA)`,
      }}
    >
      {event.cover ? (
        <img
          src={event.cover}
          alt={event.titre}
          className={styles.coverImage}
        />
      ) : (
        <CatIcon size={48} className={styles.coverIconFallback} strokeWidth={1.2} />
      )}

      {event.raison === "a_la_une" && (
        <div className={`${styles.badgeTopLeft} ${styles.badgeUne}`}>
          <Star size={10} fill="white" />
          À la une
        </div>
      )}
      {event.raison === "populaire" && (
        <div className={`${styles.badgeTopLeft} ${styles.badgeHot}`}>
          <Flame size={11} fill="white" />
          Populaire
        </div>
      )}
      {!event.raison && event.hot && (
        <div className={`${styles.badgeTopLeft} ${styles.badgeHot}`}>
          <Flame size={11} fill="white" />
          HOT
        </div>
      )}
      {(!event.raison || event.raison === "bon_plan") && !event.hot && event.has_bon_plan && (
        <div className={`${styles.badgeTopLeft} ${styles.badgeDeal}`}>
          <Zap size={10} fill="white" />
          -{event.reduction_max}%
        </div>
      )}
      {!event.raison && !event.hot && !event.has_bon_plan && isFree && (
        <div className={`${styles.badgeTopLeft} ${styles.badgeFree}`}>
          GRATUIT
        </div>
      )}

      {showLikeButton && (
        <button
          onClick={onLike}
          className={`${styles.likeBtn} ${liked ? styles.liked : ""}`}
          aria-label={liked ? "Retirer des favoris" : "Ajouter aux favoris"}
        >
          <Heart
            size={14}
            fill={liked ? "currentColor" : "none"}
          />
        </button>
      )}
    </div>
  );
}

// Badge de la catégorie
function CategoryBadge({ categorie, CatIcon, catColor }) {
  if (!categorie) return null;
  return (
    <span
      className={styles.categoryBadge}
      style={{
        background: `${catColor}15`,
        color: catColor,
      }}
    >
      <CatIcon size={10} />
      {categorie.nom}
    </span>
  );
}

// Prix lisible : « 30 DT », « 17.50 DT »
function formatPrix(valeur) {
  const n = Number(valeur);
  return Number.isInteger(n) ? `${n} DT` : `${n.toFixed(2)} DT`;
}

// Prix affiché sur la carte (avec l'ancien prix barré pour un bon plan)
function PriceDisplay({ event, priceLabel }) {
  return (
    <div className={styles.price}>
      {event.has_bon_plan && event.prix_original && (
        <span className={styles.priceOld}>{formatPrix(event.prix_original)}</span>
      )}
      <span
        className={`${styles.priceCurrent} ${event.has_bon_plan ? styles.deal : ""}`}
      >
        {priceLabel}
      </span>
    </div>
  );
}