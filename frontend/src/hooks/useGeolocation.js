import { useState, useCallback } from "react";

// Position de l'utilisateur (géolocalisation)
export function useGeolocation() {
  const [position, setPosition] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [denied, setDenied] = useState(false);

  const requestPosition = useCallback(() => {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        const err = "Géolocalisation non supportée par votre navigateur";
        setError(err);
        reject(new Error(err));
        return;
      }

      setLoading(true);
      setError(null);
      setDenied(false);

      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const coords = {
            latitude: pos.coords.latitude,
            longitude: pos.coords.longitude,
            accuracy: pos.coords.accuracy,
          };
          setPosition(coords);
          setLoading(false);
          resolve(coords);
        },
        (err) => {
          setLoading(false);

          if (err.code === err.PERMISSION_DENIED) {
            setDenied(true);
            setError("Vous avez refusé la géolocalisation");
          } else if (err.code === err.POSITION_UNAVAILABLE) {
            setError("Position indisponible");
          } else if (err.code === err.TIMEOUT) {
            setError("La détection a pris trop de temps");
          } else {
            setError(err.message || "Erreur de géolocalisation");
          }

          reject(err);
        },
        {
          enableHighAccuracy: true,
          timeout: 10000,
          maximumAge: 60000,
        }
      );
    });
  }, []);

  return {
    position,
    loading,
    error,
    denied,
    requestPosition,
  };
}