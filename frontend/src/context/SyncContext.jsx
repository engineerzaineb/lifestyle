import { useState, useEffect, useRef, useCallback, useMemo } from "react";
import { useLocation } from "react-router-dom";
import { useAuth } from "./useAuth";
import { SyncContext } from "./SyncContextValue";
import {
  fetchNotifications, marquerVues, marquerLue, toutMarquerLu,
} from "../services/notificationService";
import { fetchAdminStats } from "../services/adminService";
import { getCurrentUser } from "../services/authService";

const INTERVALLE_MS = 10000;
const CANAL = "lifestyle-sync";

// Synchronisation des données de l'utilisateur connecté
export function SyncProvider({ children }) {
  const { user } = useAuth();
  return <SyncInner key={user?.id ?? "anonyme"}>{children}</SyncInner>;
}

// Rafraîchit les notifications et les chiffres toutes les 10 secondes
function SyncInner({ children }) {
  const { user, isAuthenticated, updateUser } = useAuth();
  const location = useLocation();

  const [notifs, setNotifs] = useState([]);
  const [nonVues, setNonVues] = useState(0);
  const [nonLues, setNonLues] = useState(0);
  const [adminStats, setAdminStats] = useState(null);
  const [version, setVersion] = useState(0);
  const [idsLus, setIdsLus] = useState(() => new Set());
  const [toutLuJusqua, setToutLuJusqua] = useState(null);

  const userRef = useRef(user);
  const updateUserRef = useRef(updateUser);
  useEffect(() => { userRef.current = user; updateUserRef.current = updateUser; });

  const signatureRef = useRef(null);
  const enCoursRef = useRef(false);
  const relancerRef = useRef(false);
  const actionSeqRef = useRef(0);
  const canalRef = useRef(null);
  const rafraichirRef = useRef(null);

  const synchroniserCompte = useCallback(async () => {
    try {
      const frais = await getCurrentUser();
      const actuel = userRef.current;
      if (!frais || !actuel) return;
      const change = Object.keys(frais).some(
        (k) => JSON.stringify(frais[k]) !== JSON.stringify(actuel[k])
      );
      if (change) updateUserRef.current(frais);
    } catch { }
  }, []);

  const rafraichir = useCallback(async () => {
    if (!userRef.current) return;
    if (enCoursRef.current) { relancerRef.current = true; return; }
    enCoursRef.current = true;
    const seq = actionSeqRef.current;
    try {
      const data = await fetchNotifications();
      const stats = userRef.current?.role === "admin" ? await fetchAdminStats() : null;
      if (seq !== actionSeqRef.current) { relancerRef.current = true; return; }

      const liste = (data.results || []).slice(0, 10);
      setNotifs((prev) => (JSON.stringify(prev) === JSON.stringify(liste) ? prev : liste));
      setNonVues(data.non_vues || 0);
      setNonLues(data.non_lues || 0);
      if (stats) setAdminStats((prev) => (JSON.stringify(prev) === JSON.stringify(stats) ? prev : stats));

      const signature = [
        liste[0]?.id ?? 0, data.count,
        stats?.demandes?.en_attente, stats?.events?.en_attente,
        stats?.categories?.en_attente, stats?.users?.inactifs,
      ].join("|");
      const premiere = signatureRef.current === null;
      if (!premiere && signature !== signatureRef.current) {
        setVersion((v) => v + 1);
      }
      if (premiere || signature !== signatureRef.current) synchroniserCompte();
      signatureRef.current = signature;
    } catch { }
    finally {
      enCoursRef.current = false;
      if (relancerRef.current) { relancerRef.current = false; rafraichirRef.current?.(); }
    }
  }, [synchroniserCompte]);
  useEffect(() => { rafraichirRef.current = rafraichir; }, [rafraichir]);

  const diffuser = useCallback((message) => {
    try { canalRef.current?.postMessage(message); } catch { }
  }, []);

  useEffect(() => {
    if (!isAuthenticated) return undefined;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") rafraichir();
    }, INTERVALLE_MS);
    const surRetour = () => { if (document.visibilityState === "visible") rafraichir(); };
    window.addEventListener("focus", surRetour);
    document.addEventListener("visibilitychange", surRetour);

    let canal = null;
    if (typeof BroadcastChannel !== "undefined") {
      canal = new BroadcastChannel(CANAL);
      canal.onmessage = ({ data: m }) => {
        actionSeqRef.current += 1;
        if (m?.type === "vues") setNonVues(0);
        if (m?.type === "lue") setIdsLus((s) => new Set(s).add(m.id));
        if (m?.type === "tout-lu") setToutLuJusqua((j) => Math.max(j ?? 0, m.jusqua ?? 0));
        rafraichir();
      };
      canalRef.current = canal;
    }
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", surRetour);
      document.removeEventListener("visibilitychange", surRetour);
      if (canal) canal.close();
      canalRef.current = null;
    };
  }, [isAuthenticated, rafraichir]);

  useEffect(() => {
    if (isAuthenticated) rafraichirRef.current?.();
  }, [location.pathname, isAuthenticated]);

  const estLue = useCallback(
    (n) => !!n && (n.lue || idsLus.has(n.id) || (toutLuJusqua !== null && n.id <= toutLuJusqua)),
    [idsLus, toutLuJusqua]
  );

  const voirTout = useCallback(async () => {
    actionSeqRef.current += 1;
    setNonVues(0);
    try { await marquerVues(); } catch { }
    diffuser({ type: "vues" });
    rafraichir();
  }, [diffuser, rafraichir]);

  const marquerUneLue = useCallback(async (n) => {
    if (!n || estLue(n)) return;
    actionSeqRef.current += 1;
    setIdsLus((s) => new Set(s).add(n.id));
    setNonLues((v) => Math.max(0, v - 1));
    try { await marquerLue(n.id); } catch { }
    diffuser({ type: "lue", id: n.id });
    rafraichir();
  }, [estLue, diffuser, rafraichir]);

  const toutLire = useCallback(async (idPlusRecent = 0) => {
    actionSeqRef.current += 1;
    const jusqua = Math.max(idPlusRecent || 0, notifs[0]?.id ?? 0);
    setToutLuJusqua((j) => Math.max(j ?? 0, jusqua));
    setNonLues(0);
    try { await toutMarquerLu(); } catch { }
    diffuser({ type: "tout-lu", jusqua });
    rafraichir();
  }, [notifs, diffuser, rafraichir]);

  const signalerChangement = useCallback(() => {
    diffuser({ type: "changement" });
    rafraichir();
  }, [diffuser, rafraichir]);

  const value = useMemo(() => ({
    notifs, nonVues, nonLues, adminStats, version,
    estLue, voirTout, marquerUneLue, toutLire, signalerChangement,
  }), [notifs, nonVues, nonLues, adminStats, version,
    estLue, voirTout, marquerUneLue, toutLire, signalerChangement]);

  return <SyncContext.Provider value={value}>{children}</SyncContext.Provider>;
}
