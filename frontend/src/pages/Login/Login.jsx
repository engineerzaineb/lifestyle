import { useState, startTransition } from "react";
import { Link, useNavigate, useLocation } from "react-router-dom";
import {
  Mail, Lock, Eye, EyeOff, ArrowRight, Check, AlertCircle
} from "lucide-react";
import { useAuth } from "../../context/useAuth";
import { login as loginApi } from "../../services/authService";
import SocialLogin from "../../components/SocialLogin/SocialLogin";
import styles from "./Login.module.css";

// Page de connexion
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

  // Page où revenir après la connexion (seulement une adresse interne, jamais un autre site)
  const suivant = new URLSearchParams(location.search).get("suivant");
  const suivantSur = suivant && suivant.startsWith("/") && !suivant.startsWith("//") ? suivant : null;
  const redirectTo = location.state?.from || suivantSur || null;

  const validate = () => {
    const newErrors = {};
    if (!email.trim()) newErrors.email = "Email requis";
    else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) newErrors.email = "Email invalide";
    if (!password) newErrors.password = "Mot de passe requis";
    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  // Connexion par e-mail et mot de passe
  const handleSubmit = async (e) => {
    e.preventDefault();
    setGlobalError("");
    if (!validate()) return;

    setIsLoading(true);

    try {
      const response = await loginApi({
        email: email.trim().toLowerCase(),
        password,
      });

      const { access, refresh, user } = response;

      // Connexion et changement de page ensemble, sinon la page de connexion renvoie à l'accueil
      startTransition(() => {
        login(user, access, refresh);
        if (redirectTo) {
          navigate(redirectTo);
        } else if (user.role === "admin") {
          navigate("/admin");
        } else if (user.is_organisateur) {
          navigate("/dashboard");
        } else {
          navigate("/home");
        }
      });
    } catch (err) {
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

  // Fin de la connexion Google/Facebook (un nouveau compte choisit d'abord ses centres d'intérêt)
  const finishSocialLogin = ({ access, refresh, user, nouveau }) => {
    startTransition(() => {
      login(user, access, refresh);
      if (nouveau) navigate("/onboarding/interests");
      else if (redirectTo) navigate(redirectTo);
      else if (user.role === "admin") navigate("/admin");
      else if (user.is_organisateur) navigate("/dashboard");
      else navigate("/home");
    });
  };

  return (
    <div className={styles.page}>
      <div className={styles.container}>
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
          <div className={styles.field}>
            <label className={styles.label}>Email</label>
            <div className={`${styles.inputWrapper} ${errors.email ? styles.error : ""}`}>
              <span className={styles.inputIcon}><Mail size={15} /></span>
              <input
                type="email"
                value={email}
                onChange={(e) => { setEmail(e.target.value); setErrors((prev) => ({ ...prev, email: undefined })); }}
                placeholder="vous@exemple.tn"
                className={styles.input}
                autoFocus
                autoComplete="email"
              />
            </div>
            {errors.email && <p className={styles.errorMsg}>{errors.email}</p>}
          </div>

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
                onChange={(e) => { setPassword(e.target.value); setErrors((prev) => ({ ...prev, password: undefined })); }}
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

        <SocialLogin onSuccess={finishSocialLogin} onError={setGlobalError} />

        <p className={styles.registerLink}>
          Pas encore de compte ?{" "}
          <Link to="/register">Créer un compte</Link>
        </p>
      </div>
    </div>
  );
}
