"""Table unique des règles de routage et construction des messages de notification."""

from typing import Any

# Cibles possibles : "ALL_SECRETAIRES", "RDV_PARENT", "RDV_PEDIATRE"
NOTIFICATION_RULES: dict[tuple[str, str], tuple[str, ...]] = {
    ("RDV_CREE", "PARENT"): ("ALL_SECRETAIRES",),
    ("RDV_CREE", "SECRETAIRE"): ("RDV_PARENT",),
    ("RDV_CONFIRME", "SECRETAIRE"): ("RDV_PARENT",),
    ("RDV_ANNULE", "PARENT"): ("ALL_SECRETAIRES",),
    ("RDV_ANNULE", "SECRETAIRE"): ("RDV_PARENT",),
    ("RDV_REPROGRAMME", "PARENT"): ("ALL_SECRETAIRES",),
    ("RDV_REPROGRAMME", "SECRETAIRE"): ("RDV_PARENT",),
    ("RDV_TERMINE", "PEDIATRE"): ("RDV_PARENT", "ALL_SECRETAIRES"),
    ("FACTURE_EMISE", "SECRETAIRE"): ("RDV_PARENT",),
    ("FACTURE_EMISE", "PEDIATRE"): ("RDV_PARENT",),
}


def format_notification_message(
    notif_type: str,
    recipient_role: str,
    actor_role: str,
    rdv: Any,
    extra_info: dict[str, Any] | None = None,
) -> str:
    """Construit le message français adapté au destinataire et à l'événement."""
    date_fr = rdv.date.strftime("%d/%m/%Y")
    heure_fr = rdv.heure.strftime("%H:%M")
    ped_nom = rdv.pediatre.get_nom_complet()
    parent_nom = rdv.parent.get_nom_complet()
    enfant_prenom = rdv.enfant.prenom

    if notif_type == "RDV_CREE":
        if recipient_role == "SECRETAIRE":
            return (
                f"Nouveau rendez-vous : {parent_nom}, enfant {enfant_prenom}, "
                f"le {date_fr} à {heure_fr} avec Dr {ped_nom} (en attente de confirmation)."
            )
        return (
            f"Votre rendez-vous du {date_fr} à {heure_fr} avec Dr {ped_nom} "
            f"pour {enfant_prenom} a été enregistré par la secrétaire."
        )

    if notif_type == "RDV_CONFIRME":
        return (
            f"Votre rendez-vous du {date_fr} à {heure_fr} avec Dr {ped_nom} "
            f"pour {enfant_prenom} a été confirmé par la secrétaire."
        )

    if notif_type == "RDV_ANNULE":
        if recipient_role == "SECRETAIRE":
            return (
                f"Rendez-vous annulé par le parent : {parent_nom}, enfant {enfant_prenom}, "
                f"prévu le {date_fr} à {heure_fr} avec Dr {ped_nom}."
            )
        return (
            f"Votre rendez-vous du {date_fr} à {heure_fr} avec Dr {ped_nom} "
            f"pour {enfant_prenom} a été annulé par la secrétaire."
        )

    if notif_type == "RDV_REPROGRAMME":
        if recipient_role == "SECRETAIRE":
            return (
                f"Rendez-vous reprogrammé par le parent : {parent_nom}, enfant {enfant_prenom}, "
                f"nouveau créneau le {date_fr} à {heure_fr} avec Dr {ped_nom}."
            )
        return (
            f"Votre rendez-vous avec Dr {ped_nom} pour {enfant_prenom} "
            f"a été reprogrammé au {date_fr} à {heure_fr} par la secrétaire."
        )

    if notif_type == "RDV_TERMINE":
        if recipient_role == "SECRETAIRE":
            return (
                f"Consultation terminée : {enfant_prenom} ({parent_nom}) avec Dr {ped_nom} "
                f"(RDV du {date_fr} à {heure_fr})."
            )
        return (
            f"Votre rendez-vous du {date_fr} à {heure_fr} avec Dr {ped_nom} "
            f"pour {enfant_prenom} est terminé (consultation clôturée)."
        )

    if notif_type == "FACTURE_EMISE":
        info = extra_info or {}
        numero = info.get("numero", "")
        montant = info.get("montant")
        montant_txt = f"{float(montant):.2f} €" if montant is not None else ""
        detail = f" ({numero}, {montant_txt})" if numero and montant_txt else ""
        return (
            f"Une facture{detail} a été émise pour la consultation de {enfant_prenom} "
            f"du {date_fr} avec Dr {ped_nom}."
        )

    return f"Mise à jour sur le rendez-vous #{rdv.id} ({enfant_prenom})."
