import { useState, useEffect } from "react";
import HeroLanding from "../components/HeroLanding/HeroLanding";
import Ticker from "../components/Ticker/Ticker";
import Stats from "../components/Stats/Stats";
import CategoriesGrid from "../components/CategoriesGrid/CategoriesGrid";
import EventsGrid from "../components/EventsGrid/EventsGrid";
import Header from "../components/Header/Header";
import HowItWorks from "../components/HowItWorks/HowItWorks";
import OrganizerCTA from "../components/OrganizerCTA/OrganizerCTA";
import Testimonials from "../components/Testimonials/Testimonials";
import FAQ from "../components/FAQ/FAQ";
import CTAFinal from "../components/CTAFinal/CTAFinal";
import { fetchIncontournables } from "../services/eventService";

// Page d'accueil du visiteur
export default function LandingPage() {
  // Événements à la une, bons plans et populaires (vrais événements de la base)
  const [incontournables, setIncontournables] = useState([]);
  const [chargement, setChargement] = useState(true);

  useEffect(() => {
    fetchIncontournables()
      .then((data) => setIncontournables(data.results || []))
      .catch((err) => console.error("Erreur événements incontournables :", err))
      .finally(() => setChargement(false));
  }, []);

  return (
    <>
      <HeroLanding />

      <Ticker />

      <Stats />

      <CategoriesGrid />

      {(chargement || incontournables.length > 0) && (
        <section style={{ padding: "80px 24px", background: "var(--color-surface)" }}>
          <div className="container">
            <Header
              eyebrow="À l'affiche"
              title={<>Les événements <em>incontournables</em></>}
              subtitle="À la une, bons plans et les plus populaires du moment"
            />
            <div style={{ marginTop: 40 }}>
              <EventsGrid events={incontournables} loading={chargement} skeletonCount={3} columns={3} />
            </div>
          </div>
        </section>
      )}

      <HowItWorks />

      <OrganizerCTA />

      <Testimonials />

      <FAQ />

      <CTAFinal />
    </>
  );
}