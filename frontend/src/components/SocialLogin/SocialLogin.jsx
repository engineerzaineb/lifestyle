import { useEffect, useRef } from "react";
import { loginWithGoogle, loginWithFacebook } from "../../services/authService";
import styles from "./SocialLogin.module.css";

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || "";
const FACEBOOK_APP_ID = import.meta.env.VITE_FACEBOOK_APP_ID || "";
const FACEBOOK_API_VERSION = import.meta.env.VITE_FACEBOOK_API_VERSION || "v22.0";

// Charge le SDK de Facebook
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

let chargementGoogle = null;
// Charge le script de connexion Google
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

// Boutons Google et Facebook (connexion ou inscription : le compte est créé s'il n'existe pas)
export default function SocialLogin({ onSuccess, onError, separateur = "OU CONTINUER AVEC", verbe = "Continuer" }) {
  // Garde les fonctions reçues à jour pour les réponses de Google et Facebook
  const rappels = useRef({ onSuccess, onError });
  useEffect(() => {
    rappels.current = { onSuccess, onError };
  });
  const signalerErreur = (message) => rappels.current.onError(message);

  useEffect(() => { chargerSdkFacebook(); }, []);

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
              signalerErreur("Connexion Google annulée.");
              return;
            }
            try {
              const data = await loginWithGoogle(resp.access_token, "access_token");
              rappels.current.onSuccess(data);
            } catch {
              signalerErreur("Échec de la connexion Google.");
            }
          },
          error_callback: (err) => {
            signalerErreur(
              err?.type === "popup_closed"
                ? "Connexion Google annulée."
                : "Impossible d'ouvrir la fenêtre Google. Autorisez les fenêtres pop-up pour ce site."
            );
          },
        });
      })
      .catch(() => { if (actif) signalerErreur("Impossible de charger Google."); });
    return () => { actif = false; };
  }, []);

  // Bouton Google
  const handleGoogleLogin = () => {
    signalerErreur("");
    if (!GOOGLE_CLIENT_ID) {
      signalerErreur(
        "La connexion Google n'est pas encore configurée (clé Client ID manquante)."
      );
      return;
    }
    if (!googleClientRef.current) {
      signalerErreur("Google est encore en cours de chargement. Réessayez dans un instant.");
      return;
    }
    googleClientRef.current.requestAccessToken();
  };

  // Bouton Facebook
  const handleFacebookLogin = () => {
    signalerErreur("");
    if (!FACEBOOK_APP_ID) {
      signalerErreur(
        "La connexion Facebook n'est pas encore configurée (VITE_FACEBOOK_APP_ID manquant)."
      );
      return;
    }
    if (!window.FB) {
      signalerErreur("Facebook est encore en cours de chargement. Réessayez dans un instant.");
      return;
    }
    window.FB.login(
      (response) => {
        const token = response?.authResponse?.accessToken;
        if (!token) {
          signalerErreur("Connexion Facebook annulée.");
          return;
        }
        loginWithFacebook(token)
          .then((data) => rappels.current.onSuccess(data))
          .catch(() => signalerErreur("Échec de la connexion Facebook."));
      },
      { scope: "email" }
    );
  };

  return (
    <>
      <div className={styles.divider}>{separateur}</div>

      <div className={styles.oauthGrid}>
        <button type="button" className={styles.oauthBtn} onClick={handleGoogleLogin}>
          <GoogleIcon /> {verbe} avec Google
        </button>
        <button type="button" className={styles.oauthBtn} onClick={handleFacebookLogin}>
          <FacebookIcon /> {verbe} avec Facebook
        </button>
      </div>
    </>
  );
}

// Icône Google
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

// Icône Facebook
function FacebookIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="#1877F2">
      <path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z" />
    </svg>
  );
}