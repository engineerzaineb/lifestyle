import { useState, useEffect, useRef } from "react";
import { Link, useNavigate, useLocation } from "react-router-dom";
import {
  Mail, Lock, Eye, EyeOff, ArrowRight, Check, AlertCircle
} from "lucide-react";
import { useAuth } from "../../context/useAuth";
import {
  login as loginApi,
  loginWithGoogle,
  loginWithFacebook,
} from "../../services/authService";
import styles from "./Login.module.css";

// Client ID Google fourni par le compte développeur de TWINKLE (via .env front).
// Tant qu'il est vide, le bouton Google prévient que la config est manquante.
const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || "";
// Identifiant de l'application Meta for Developers (Facebook Login), via .env front
const FACEBOOK_APP_ID = import.meta.env.VITE_FACEBOOK_APP_ID || "";
const FACEBOOK_API_VERSION = import.meta.env.VITE_FACEBOOK_API_VERSION || "v22.0";

// Le SDK Facebook est chargé à l'ouverture de la page : la fenêtre de connexion
// doit s'ouvrir directement au clic, sinon le navigateur la bloque.
function chargerSdkFacebook() {
  if (!FACEBOOK_APP_ID || window.FB || document.getElementById("facebook-jssdk")) return;
  window.fbAsyncInit = () => {
    window.FB.init({ appId: FACEBOOK_APP_ID, cookie: false, xfbml: false, version: FACEBOOK_API_VERSION });
  };
  const s = document.createElement("script");
  s.id = "facebook-jssdk";
  s.src = "https://connect.facebook.net/fr_FR/sdk.js";
  s.async = true;
  s.defer = true;
  document.body.appendChild(s);
}

// Le script Google Identity Services est chargé une seule fois pour toute l'application.
let chargementGoogle = null;
function chargerGoogle() {
  if (window.google?.accounts?.id) return Promise.resolve();
  if (!chargementGoogle) {
    chargementGoogle = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = "https://accounts.google.com/gsi/client";
      s.async = true;
      s.onload = resolve;
      s.onerror = () => { chargementGoogle = null; reject(new Error("gsi")); };
      document.body.appendChild(s);
    });
  }
  return chargementGoogle;
}

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(true);
  const [errors, setErrors] = useState({});
  const [globalError, setGlobalError] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  // Page de destination après login
  const redirectTo = location.state?.from || null;

  useEffect(() => { chargerSdkFacebook(); }, []);

  // Validation du formulaire
  const validate = () => {
    const newErrors = {};
    if (!email.trim()) newErrors.email = "Email requis";
    else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) newErrors.email = "Email invalide";
    if (!password) newErrors.password = "Mot de passe requis";
    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  // Soumission : appelle le vrai backend Django
  const handleSubmit = async (e) => {
    e.preventDefault();
    setGlobalError("");
    if (!validate()) return;

    setIsLoading(true);

    try {
      // Appel API vers POST /api/auth/login/
      const response = await loginApi({
        email: email.trim().toLowerCase(),
        password,
      });

      // Le backend renvoie { access, refresh, user }
      const { access, refresh, user } = response;

      // Stocke tout dans le AuthContext (qui sauvegarde aussi dans localStorage)
      login(user, access, refresh);

      // Redirection selon le rôle de l'utilisateur
      // Redirection selon le rôle de l'utilisateur
        if (redirectTo) {
          navigate(redirectTo);
        } else if (user.role === "admin") {
          navigate("/admin");
        } else if (user.is_organisateur) {
          navigate("/dashboard");
        } else {
          navigate("/home");
        }
    } catch (err) {
      // Gestion des erreurs du backend
      if (err.response?.status === 401) {
        setGlobalError("Email ou mot de passe incorrect.");
      } else if (err.response?.data?.detail) {
        setGlobalError(err.response.data.detail);
      } else if (err.response?.data?.email) {
        setErrors({ email: err.response.data.email[0] });
      } else if (err.response?.data?.password) {
        setErrors({ password: err.response.data.password[0] });
      } else if (err.message === "Network Error") {
        setGlobalError("Impossible de joindre le serveur. Vérifiez votre connexion.");
      } else {
        setGlobalError("Une erreur est survenue. Réessayez.");
      }
    } finally {
      setIsLoading(false);
    }
  };

  // Une fois le { access, refresh, user } reçu du backend (login social),
  // on fait exactement comme le login classique : on stocke et on redirige.
  const finishSocialLogin = ({ access, refresh, user }) => {
    login(user, access, refresh);
    if (redirectTo) navigate(redirectTo);
    else if (user.role === "admin") navigate("/admin");
    else if (user.is_organisateur) navigate("/dashboard");
    else navigate("/home");
  };

  // Connexion Google : notre bouton « Continuer avec Google ».
  // Au clic, Google ouvre sa fenêtre de connexion avec le choix du compte
  // (« Utiliser un autre compte » compris). Aucune adresse n'est affichée sur la page.
  // Le script Google est chargé dès l'ouverture de la page : la fenêtre doit
  // s'ouvrir directement au clic, sinon le navigateur la bloque.
  const googleClientRef = useRef(null);
  useEffect(() => {
    if (!GOOGLE_CLIENT_ID) return;
    let actif = true;
    chargerGoogle()
      .then(() => {
        if (!actif) return;
        googleClientRef.current = window.google.accounts.oauth2.initTokenClient({
          client_id: GOOGLE_CLIENT_ID,
          scope: "openid email profile",
          prompt: "select_account",
          callback: async (resp) => {
            if (resp.error || !resp.access_token) {
              setGlobalError("Connexion Google annulée.");
              return;
            }
            try {
              const data = await loginWithGoogle(resp.access_token, "access_token");
              finishSocialLogin(data);
            } catch {
              setGlobalError("Échec de la connexion Google.");
            }
          },
          error_callback: (err) => {
            setGlobalError(
              err?.type === "popup_closed"
                ? "Connexion Google annulée."
                : "Impossible d'ouvrir la fenêtre Google. Autorisez les fenêtres pop-up pour ce site."
            );
          },
        });
      })
      .catch(() => { if (actif) setGlobalError("Impossible de charger Google."); });
    return () => { actif = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleGoogleLogin = () => {
    setGlobalError("");
    if (!GOOGLE_CLIENT_ID) {
      setGlobalError(
        "La connexion Google n'est pas encore configurée (clé Client ID manquante)."
      );
      return;
    }
    if (!googleClientRef.current) {
      setGlobalError("Google est encore en cours de chargement. Réessayez dans un instant.");
      return;
    }
    googleClientRef.current.requestAccessToken();
  };

  // Connexion Facebook : nécessite le SDK Facebook + App ID (côté entreprise).
  const handleFacebookLogin = () => {
    setGlobalError("");
    if (!FACEBOOK_APP_ID) {
      setGlobalError(
        "La connexion Facebook n'est pas encore configurée (VITE_FACEBOOK_APP_ID manquant)."
      );
      return;
    }
    if (!window.FB) {
      setGlobalError("Facebook est encore en cours de chargement. Réessayez dans un instant.");
      return;
    }
    window.FB.login(
      (response) => {
        const token = response?.authResponse?.accessToken;
        if (!token) {
          setGlobalError("Connexion Facebook annulée.");
          return;
        }
        loginWithFacebook(token)
          .then(finishSocialLogin)
          .catch(() => setGlobalError("Échec de la connexion Facebook."));
      },
      { scope: "email" }
    );
  };

  return (
    <div className={styles.page}>
      <div className={styles.container}>
        {/* Logo */}
        <div className={styles.logoWrapper}>
          <div className={styles.logoIcon}>E</div>
        </div>

        <h1 className={styles.title}>
          Bon retour sur <span className={styles.titleEm}>Eventu</span>
        </h1>
        <p className={styles.subtitle}>
          Connectez-vous pour accéder à votre espace
        </p>

        {globalError && (
          <div className={styles.globalError}>
            <AlertCircle size={14} style={{ display: "inline", marginRight: 6, verticalAlign: "middle" }} />
            {globalError}
          </div>
        )}

        <form onSubmit={handleSubmit} className={styles.form}>
          {/* Email */}
          <div className={styles.field}>
            <label className={styles.label}>Email</label>
            <div className={`${styles.inputWrapper} ${errors.email ? styles.error : ""}`}>
              <span className={styles.inputIcon}><Mail size={15} /></span>
              <input
                type="email"
                value={email}
                onChange={(e) => { setEmail(e.target.value); setErrors({ ...errors, email: undefined }); }}
                placeholder="vous@exemple.tn"
                className={styles.input}
                autoFocus
                autoComplete="email"
              />
            </div>
            {errors.email && <p className={styles.errorMsg}>{errors.email}</p>}
          </div>

          {/* Mot de passe */}
          <div className={styles.field}>
            <div className={styles.fieldHeader}>
              <label className={styles.label}>Mot de passe</label>
              <Link to="/forgot-password" className={styles.forgotLink}>
                Oublié ?
              </Link>
            </div>
            <div className={`${styles.inputWrapper} ${errors.password ? styles.error : ""}`}>
              <span className={styles.inputIcon}><Lock size={15} /></span>
              <input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => { setPassword(e.target.value); setErrors({ ...errors, password: undefined }); }}
                placeholder="Votre mot de passe"
                className={styles.input}
                autoComplete="current-password"
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className={styles.inputBtn}
              >
                {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
              </button>
            </div>
            {errors.password && <p className={styles.errorMsg}>{errors.password}</p>}
          </div>

          {/* Se souvenir de moi */}
          <label className={styles.remember}>
            <button
              type="button"
              onClick={() => setRemember(!remember)}
              className={`${styles.checkbox} ${remember ? styles.checked : ""}`}
            >
              {remember && <Check size={11} strokeWidth={3} />}
            </button>
            Se souvenir de moi
          </label>

          {/* Bouton de connexion */}
          <button
            type="submit"
            disabled={isLoading}
            className={styles.btnSubmit}
          >
            {isLoading ? (
              <>
                <span className={styles.spinner} />
                Connexion...
              </>
            ) : (
              <>
                Se connecter
                <ArrowRight size={14} />
              </>
            )}
          </button>
        </form>

        {/* Séparateur */}
        <div className={styles.divider}>OU CONTINUER AVEC</div>

        {/* OAuth */}
        <div className={styles.oauthGrid}>
          <button
            type="button"
            className={styles.oauthBtn}
            onClick={handleGoogleLogin}
          >
            <GoogleIcon /> Continuer avec Google
          </button>
          <button
            type="button"
            className={styles.oauthBtn}
            onClick={handleFacebookLogin}
          >
            <FacebookIcon /> Continuer avec Facebook
          </button>
        </div>

        <p className={styles.registerLink}>
          Pas encore de compte ?{" "}
          <Link to="/register">Créer un compte</Link>
        </p>
      </div>
    </div>
  );
}

// Icônes SVG inline pour Google et Facebook
function GoogleIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24">
      <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" />
      <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" />
      <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" />
      <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" />
    </svg>
  );
}

function FacebookIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="#1877F2">
      <path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z" />
    </svg>
  );
}