import { useState, useEffect } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import {
  Home, Compass, Mail, LogIn, UserPlus, Menu, X,
  Plus, Calendar, FileText, User, LogOut, Settings,
  ShieldCheck, Sparkles, Heart, Package, ScanLine,
} from "lucide-react";
import styles from "./Navbar.module.css";
import NotifBell from "../NotifBell/NotifBell";
import NavSearch from "../NavSearch/NavSearch";

// Barre de navigation (liens, notifications, menu du compte)
export default function Navbar({ user = null, onLogout }) {
  const [scrolled, setScrolled] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    const handle = () => setScrolled(window.scrollY > 30);
    window.addEventListener("scroll", handle);
    return () => window.removeEventListener("scroll", handle);
  }, []);

  // Nouvelle page : on ferme les menus (détecté pendant l'affichage, sans effet)
  const [pageVue, setPageVue] = useState(location.key);
  if (pageVue !== location.key) {
    setPageVue(location.key);
    setMobileMenuOpen(false);
    setUserMenuOpen(false);
  }

  return (
    <>
      <header className={`${styles.header} ${scrolled ? styles.scrolled : ""}`}>
        <div className={styles.inner}>
          <Link to="/" className={styles.logo}>
            <div className={styles.logoIcon}>E</div>
            <span className={styles.logoText}>Eventu</span>
          </Link>

          <nav className={styles.nav}>
            <NavbarLink to="/" icon={Home} label="Home" />
            <NavbarLink to="/discover" icon={Compass} label="Découvrir" />
            <NavbarLink to="/contact" icon={Mail} label="Contact" />
          </nav>

          <NavSearch />

          <div className={styles.rightZone}>
            {user ? (
              <ConnectedActions
                user={user}
                userMenuOpen={userMenuOpen}
                setUserMenuOpen={setUserMenuOpen}
                onLogout={onLogout}
              />
            ) : (
              <GuestActions />
            )}

            <button
              onClick={() => setMobileMenuOpen(true)}
              className={styles.mobileTrigger}
              aria-label="Ouvrir le menu"
            >
              <Menu size={16} />
            </button>
          </div>
        </div>
      </header>

      {mobileMenuOpen && (
        <MobileDrawer user={user} onClose={() => setMobileMenuOpen(false)} onLogout={onLogout} />
      )}
    </>
  );
}

// Lien de la barre de navigation
function NavbarLink({ to, icon: Icon, label }) {
  return (
    <NavLink
      to={to}
      end={to === "/"}
      className={({ isActive }) =>
        `${styles.navLink} ${isActive ? styles.navLinkActive : ""}`
      }
    >
      <Icon size={14} />
      {label}
    </NavLink>
  );
}

// Boutons Connexion et Inscription du visiteur
function GuestActions() {
  return (
    <div className={styles.guestActions}>
      <Link to="/login" className={styles.loginBtn}>
        <LogIn size={13} />
        Connexion
      </Link>
      <Link to="/register" className={styles.signupBtn}>
        <UserPlus size={13} />
        S'inscrire
      </Link>
    </div>
  );
}

// Menu du téléphone : sur petit écran, les liens de la barre sont cachés
function MobileDrawer({ user, onClose, onLogout }) {
  const isAdmin = user?.role === "admin";
  const peutOrganiser = user && (user.is_organisateur || isAdmin);
  const classe = ({ isActive }) => `${styles.mobileLink} ${isActive ? styles.mobileLinkActive : ""}`;
  const liens = [
    { to: "/", icon: Home, label: "Home" },
    { to: "/discover", icon: Compass, label: "Découvrir" },
    { to: "/contact", icon: Mail, label: "Contact" },
  ];

  return (
    <div className={styles.mobileOverlay} onClick={onClose}>
      <aside className={styles.mobileDrawer} onClick={(e) => e.stopPropagation()}>
        <div className={styles.mobileHeader}>
          <span className={styles.mobileTitle}>Menu</span>
          <button type="button" onClick={onClose} className={styles.mobileClose} aria-label="Fermer le menu">
            <X size={16} />
          </button>
        </div>

        {liens.map(({ to, icon: Icon, label }) => (
          <NavLink key={to} to={to} end={to === "/"} className={classe} onClick={onClose}>
            <Icon size={16} /> {label}
          </NavLink>
        ))}

        {user && (
          <>
            <div className={styles.mobileDivider} />
            {peutOrganiser && (
              <NavLink to="/organizer/create" className={classe} onClick={onClose}>
                <Plus size={16} /> Créer un événement
              </NavLink>
            )}
            {isAdmin && (
              <NavLink to="/admin" className={classe} onClick={onClose}>
                <Settings size={16} /> Administration
              </NavLink>
            )}
            <NavLink to="/my-reservations" className={classe} onClick={onClose}>
              <Calendar size={16} /> Mes réservations
            </NavLink>
            <NavLink to="/profile" className={classe} onClick={onClose}>
              <User size={16} /> Mon profil
            </NavLink>
          </>
        )}

        <div className={styles.mobileFooter}>
          {user ? (
            <button type="button" className={styles.mobileLogout} onClick={() => { onClose(); onLogout?.(); }}>
              <LogOut size={14} /> Déconnexion
            </button>
          ) : (
            <>
              <Link to="/login" className={styles.mobileLoginBtn} onClick={onClose}>
                <LogIn size={14} /> Connexion
              </Link>
              <Link to="/register" className={styles.mobileSignupBtn} onClick={onClose}>
                <UserPlus size={14} /> S'inscrire
              </Link>
            </>
          )}
        </div>
      </aside>
    </div>
  );
}

// Actions de l'utilisateur connecté
function ConnectedActions({ user, userMenuOpen, setUserMenuOpen, onLogout }) {
  const isAdmin = user.role === "admin";
  const peutOrganiser = user.is_organisateur || isAdmin;

  return (
    <>
      {peutOrganiser && (
        <Link to="/organizer/create" className={styles.createBtn}>
          <Plus size={13} />
          Créer
        </Link>
      )}

      {isAdmin && (
        <Link to="/admin" className={styles.adminBadge}>
          <ShieldCheck size={12} />
          Admin
        </Link>
      )}

      <NotifBell />

      <UserMenu
        user={user}
        isOpen={userMenuOpen}
        setIsOpen={setUserMenuOpen}
        onLogout={onLogout}
      />
    </>
  );
}

// Menu du compte
function UserMenu({ user, isOpen, setIsOpen, onLogout }) {
  const initials = `${user.prenom?.[0] || ""}${user.nom?.[0] || ""}`.toUpperCase();
  const fullName = `${user.prenom} ${user.nom}`;
  const isOrganizer = user.is_organisateur;
  const isAdmin = user.role === "admin";
  const peutOrganiser = isOrganizer || isAdmin;

  let avatarClass = styles.avatarUser;
  let roleClass = styles.roleUser;
  let roleLabel = "Utilisateur";

  if (isAdmin) {
    avatarClass = styles.avatarAdmin;
    roleClass = styles.roleAdmin;
    roleLabel = "Administrateur";
  } else if (isOrganizer) {
    avatarClass = styles.avatarOrganizer;
    roleClass = styles.roleOrganizer;
    roleLabel = "Organisateur";
  }

  return (
    <div className={styles.userMenuWrapper}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className={styles.userBtn}
      >
        <div className={`${styles.avatar} ${avatarClass}`}>{initials}</div>
        <span className={styles.userName}>{user.prenom}</span>
      </button>

      {isOpen && (
        <>
          <div
            onClick={() => setIsOpen(false)}
            className={styles.dropdownOverlay}
          />
          <div className={styles.dropdown}>
            <div className={styles.userCard}>
              <p className={styles.userCardName}>{fullName}</p>
              <p className={styles.userCardEmail}>{user.email}</p>
              <span className={`${styles.userCardRole} ${roleClass}`}>
                {roleLabel}
              </span>
            </div>

            <Link to="/my-reservations" className={styles.dropdownLink}>
              <Calendar size={14} />
              Mes réservations
            </Link>

            <Link to="/favoris" className={styles.dropdownLink}>
              <Heart size={14} />
              Mes favoris
            </Link>

            {peutOrganiser && (
              <>
                <Link to="/dashboard" className={styles.dropdownLink}>
                  <Sparkles size={14} />
                  Mon tableau de bord
                </Link>
                <Link to="/organizer" className={styles.dropdownLink}>
                  <Calendar size={14} />
                  Mes événements
                </Link>
                <Link to="/organizer/drafts" className={styles.dropdownLink}>
                  <FileText size={14} />
                  Brouillons
                </Link>
                {!isAdmin && (
                  <Link to="/organizer/abonnement" className={styles.dropdownLink}>
                    <Package size={14} />
                    Mon abonnement
                  </Link>
                )}
                <Link to="/controle" className={styles.dropdownLink}>
                  <ScanLine size={14} />
                  Contrôle des billets
                </Link>
              </>
            )}

            {isAdmin && (
              <>
                <Link to="/admin" className={styles.dropdownLink}>
                  <ShieldCheck size={14} />
                  Panneau admin
                </Link>
                <Link to="/admin/demandes" className={styles.dropdownLink}>
                  <FileText size={14} />
                  Demandes
                </Link>
              </>
            )}

            <Link to="/profile" className={styles.dropdownLink}>
              <User size={14} />
              Mon profil
            </Link>

            <Link to="/settings" className={styles.dropdownLink}>
              <Settings size={14} />
              Paramètres
            </Link>

            <div className={styles.dropdownDivider}>
              <button
                onClick={() => {
                  setIsOpen(false);
                  if (onLogout) onLogout();
                }}
                className={styles.logoutBtn}
              >
                <LogOut size={14} />
                Déconnexion
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}