import { Plus } from "lucide-react";
import TicketEditor from "./TicketEditor";
import {
  createEmptyTicket,
  updateTicketField,
  getTotalCapacity,
  getMinPrice,
  hasBonPlan,
} from "../../services/ticketService";
import styles from "./TicketsManager.module.css";

// Gestion des types de billets d'un événement
export default function TicketsManager({
  tickets = [],
  onChange,
  errors = {},
  maxTickets = 5,
  required = true,
}) {

  // Ajoute un type de billet
  const handleAdd = () => {
    if (tickets.length >= maxTickets) return;
    const newTicket = createEmptyTicket({
      nom: tickets.length === 0 ? "Standard" : "",
    });
    onChange([...tickets, newTicket]);
  };

  // Supprime un type de billet (il en faut au moins un)
  const handleRemove = (index) => {
    if (tickets.length <= 1) return;
    const updated = tickets.filter((_, i) => i !== index);
    onChange(updated);
  };

  // Modifie un champ d'un type de billet
  const handleFieldChange = (index, field, value) => {
    const updated = [...tickets];
    updated[index] = updateTicketField(updated[index], field, value);
    onChange(updated);
  };

  const totalCapacity = getTotalCapacity(tickets);
  const minPrice = getMinPrice(tickets);
  const hasDeals = hasBonPlan(tickets);

  return (
    <div className={styles.container}>
      <div className={styles.header}>
        <label className={styles.label}>
          Types de billets
          {required && <span className={styles.required}>*</span>}
        </label>

        {tickets.length > 0 && totalCapacity > 0 && (
          <p className={styles.summary}>
            <strong>{tickets.length}</strong> type{tickets.length > 1 ? "s" : ""} ·{" "}
            <strong>{totalCapacity}</strong> place{totalCapacity > 1 ? "s" : ""}
            {minPrice > 0 && (
              <> · dès <strong>{minPrice} DT</strong></>
            )}
            {minPrice === 0 && <> · <strong>Gratuit disponible</strong></>}
            {hasDeals && <> · <strong style={{ color: "var(--color-coral-text)" }}>Bon plan ✨</strong></>}
          </p>
        )}
      </div>

      {errors._global && (
        <div className={styles.globalError}>{errors._global}</div>
      )}

      <div className={styles.list}>
        {tickets.map((ticket, index) => (
          <TicketEditor
            key={index}
            index={index}
            ticket={ticket}
            errors={errors}
            onChange={(field, value) => handleFieldChange(index, field, value)}
            onRemove={() => handleRemove(index)}
            canRemove={tickets.length > 1}
          />
        ))}
      </div>

      <button
        type="button"
        onClick={handleAdd}
        disabled={tickets.length >= maxTickets}
        className={styles.addBtn}
      >
        <Plus size={14} />
        Ajouter un type de billet
        {tickets.length >= maxTickets && ` (max ${maxTickets})`}
      </button>
    </div>
  );
}