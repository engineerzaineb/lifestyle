import { useState, useCallback } from "react";
import { villeLaPlusProche } from "../utils/villes";

// Trouve la ville à partir de la position
export function useVilleDepuisPosition() {
  const [enCours, setEnCours] = useState(false);

  const localiser = useCallback(() => new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error("Votre navigateur ne permet pas la géolocalisation. Choisissez votre ville dans la liste."));
      return;
    }
    setEnCours(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setEnCours(false);
        const { latitude, longitude } = pos.coords;
        const proche = villeLaPlusProche(latitude, longitude);
        if (!proche) {
          reject(new Error("Votre position semble hors de Tunisie. Choisissez votre ville dans la liste."));
          return;
        }
        resolve({ ...proche, latitude, longitude });
      },
      (err) => {
        setEnCours(false);
        reject(new Error(err.code === 1
          ? "Position non partagée. Choisissez votre ville dans la liste."
          : "Position introuvable pour le moment. Choisissez votre ville dans la liste."));
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 }
    );
  }), []);

  return { localiser, enCours };
}
