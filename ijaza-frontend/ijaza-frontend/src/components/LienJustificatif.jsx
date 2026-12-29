import { useState } from "react";
import api from "../api/axios";

/**
 * Ouvre un justificatif dans un nouvel onglet.
 * Un lien <a href> n'envoie pas le jeton JWT : le fichier est donc demandé avec axios.
 */
export default function LienJustificatif({ demandeId, className = "", children }) {
  const [chargement, setChargement] = useState(false);

  async function ouvrir() {
    // Onglet ouvert pendant le clic, sinon le navigateur le bloque.
    const onglet = window.open("", "_blank");
    setChargement(true);
    try {
      const { data } = await api.get(`/demandes/${demandeId}/justificatif/`, { responseType: "blob" });
      const adresse = URL.createObjectURL(data);
      if (onglet) onglet.location.href = adresse;
      else window.location.href = adresse;
      setTimeout(() => URL.revokeObjectURL(adresse), 60000);
    } catch {
      onglet?.close();
      alert("Impossible d'ouvrir le justificatif.");
    } finally {
      setChargement(false);
    }
  }

  return (
    <button type="button" onClick={ouvrir} disabled={chargement} className={`${className} disabled:opacity-50`}>
      {children}
    </button>
  );
}
