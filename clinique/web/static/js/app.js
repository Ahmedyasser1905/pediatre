(function () {
  "use strict";

  const csrfMeta = document.querySelector('meta[name="csrf-token"]');
  const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";
  let pollTimerId = null;

  function handleUnauthorized() {
    if (pollTimerId !== null) {
      clearInterval(pollTimerId);
      pollTimerId = null;
    }
    if (window.location.pathname !== "/login" && window.location.pathname !== "/register") {
      window.location.assign("/login");
    }
  }

  async function apiFetch(url, options) {
    const opts = options ? Object.assign({}, options) : {};
    const headers = Object.assign({}, opts.headers || {});
    if (opts.method && opts.method.toUpperCase() !== "GET") {
      headers["X-CSRF-Token"] = csrfToken;
      if (opts.body && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
      }
    }
    opts.headers = headers;
    const response = await fetch(url, opts);
    if (response.status === 401) {
      handleUnauthorized();
      return { ok: false, status: 401, data: null };
    }
    let data = null;
    try {
      data = await response.json();
    } catch (_e) {
      data = null;
    }
    return { ok: response.ok, status: response.status, data: data };
  }

  function showToast(message) {
    const container = document.getElementById("toast-container");
    if (!container || !message) return;
    const toast = document.createElement("div");
    toast.className = "toast";
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(function () {
      toast.remove();
    }, 5500);
  }

  function updateBell(count) {
    const badge = document.getElementById("notif-badge");
    if (!badge) return;
    badge.textContent = String(count);
    if (count > 0) {
      badge.classList.remove("hidden");
    } else {
      badge.classList.add("hidden");
    }
  }

  function setAlert(el, type, message) {
    if (!el) return;
    el.className = "alert alert-" + type;
    el.textContent = message;
  }

  function clearAlert(el) {
    if (!el) return;
    el.className = "alert hidden";
    el.textContent = "";
  }

  // Mobile nav toggle
  const navToggle = document.getElementById("nav-toggle");
  const navMenu = document.getElementById("nav-menu");
  if (navToggle && navMenu) {
    navToggle.addEventListener("click", function () {
      navMenu.classList.toggle("open");
    });
  }

  // Print buttons
  document.querySelectorAll(".print-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      window.print();
    });
  });

  // Mes enfants: edit form population
  const childForm = document.getElementById("child-form");
  const childFormTitle = document.getElementById("child-form-title");
  const childResetBtn = document.getElementById("child-form-reset");
  if (childForm) {
    const defaultAction = childForm.getAttribute("action");
    document.querySelectorAll(".edit-child-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const id = btn.getAttribute("data-id");
        document.getElementById("child-nom").value = btn.getAttribute("data-nom") || "";
        document.getElementById("child-prenom").value = btn.getAttribute("data-prenom") || "";
        document.getElementById("child-dob").value = btn.getAttribute("data-dob") || "";
        document.getElementById("child-sexe").value = btn.getAttribute("data-sexe") || "M";
        document.getElementById("child-allergies").value = btn.getAttribute("data-allergies") || "";
        childForm.setAttribute("action", "/enfants/" + id + "/modifier");
        if (childFormTitle) childFormTitle.textContent = "Modifier l'enfant";
        if (childResetBtn) childResetBtn.classList.remove("hidden");
      });
    });

    if (childResetBtn) {
      childResetBtn.addEventListener("click", function () {
        childForm.reset();
        childForm.setAttribute("action", defaultAction);
        if (childFormTitle) childFormTitle.textContent = "Inscrire un enfant";
        childResetBtn.classList.add("hidden");
      });
    }
  }

  // Prendre un rendez-vous (5-step flow)
  const bookingApp = document.getElementById("booking-app");
  let reloadBookingSlotsFn = null;
  if (bookingApp) {
    const enfantSel = document.getElementById("book-enfant");
    const pediatreSel = document.getElementById("book-pediatre");
    const dateInput = document.getElementById("book-date");
    const slotsContainer = document.getElementById("slots-container");
    const selectedSlotText = document.getElementById("selected-slot-text");
    const motifInput = document.getElementById("book-motif");
    const feedbackEl = document.getElementById("booking-feedback");
    const confirmBtn = document.getElementById("confirm-booking-btn");
    const reloadBtn = document.getElementById("reload-slots-btn");

    let selectedSlot = null;

    function updateSelectedSlotText() {
      if (selectedSlot) {
        selectedSlotText.textContent = "Créneau sélectionné : " + selectedSlot;
      } else {
        selectedSlotText.textContent = "Aucun créneau sélectionné.";
      }
    }

    async function loadSlots(preserveSelection) {
      const prev = preserveSelection ? selectedSlot : null;
      selectedSlot = null;
      updateSelectedSlotText();

      const pedId = pediatreSel.value;
      const dateVal = dateInput.value;
      if (!pedId || !dateVal) return;

      const res = await apiFetch(
        "/api/creneaux?pediatre_id=" + encodeURIComponent(pedId) + "&date=" + encodeURIComponent(dateVal)
      );

      slotsContainer.replaceChildren();
      if (!res.ok) {
        const msg = (res.data && res.data.message_fr) || "Impossible de charger les créneaux.";
        const p = document.createElement("p");
        p.className = "muted";
        p.textContent = msg;
        slotsContainer.appendChild(p);
        return;
      }

      const slots = (res.data && res.data.creneaux) || [];
      if (slots.length === 0) {
        const p = document.createElement("p");
        p.className = "muted";
        p.textContent = "Aucun créneau disponible pour cette date.";
        slotsContainer.appendChild(p);
        return;
      }

      slots.forEach(function (heure) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "slot-btn";
        btn.textContent = heure;
        if (prev === heure) {
          btn.classList.add("selected");
          selectedSlot = heure;
          updateSelectedSlotText();
        }
        btn.addEventListener("click", function () {
          slotsContainer.querySelectorAll(".slot-btn").forEach(function (b) {
            b.classList.remove("selected");
          });
          btn.classList.add("selected");
          selectedSlot = heure;
          updateSelectedSlotText();
          clearAlert(feedbackEl);
        });
        slotsContainer.appendChild(btn);
      });
    }

    reloadBookingSlotsFn = function () {
      loadSlots(true);
    };

    pediatreSel.addEventListener("change", function () {
      loadSlots(false);
    });
    dateInput.addEventListener("change", function () {
      loadSlots(false);
    });
    reloadBtn.addEventListener("click", function () {
      loadSlots(true);
    });

    confirmBtn.addEventListener("click", async function () {
      clearAlert(feedbackEl);
      if (!selectedSlot) {
        setAlert(feedbackEl, "warning", "Veuillez sélectionner un créneau horaire.");
        return;
      }
      const motif = motifInput.value.trim();
      if (!motif) {
        setAlert(feedbackEl, "warning", "Veuillez saisir le motif de la consultation.");
        motifInput.focus();
        return;
      }

      confirmBtn.disabled = true;
      const res = await apiFetch("/api/rdv", {
        method: "POST",
        body: JSON.stringify({
          enfant_id: Number(enfantSel.value),
          pediatre_id: Number(pediatreSel.value),
          date: dateInput.value,
          heure: selectedSlot,
          motif: motif,
        }),
      });
      confirmBtn.disabled = false;

      if (!res.ok) {
        const msg = (res.data && res.data.message_fr) || "Réservation impossible.";
        setAlert(feedbackEl, "error", msg);
        await loadSlots(false);
        return;
      }

      const rdv = res.data.rdv;
      motifInput.value = "";
      await loadSlots(false);
      setAlert(
        feedbackEl,
        "success",
        "Rendez-vous #" +
          rdv.id +
          " enregistré pour " +
          rdv.enfant_nom +
          " le " +
          rdv.date_fr +
          " à " +
          rdv.heure +
          " (statut : " +
          rdv.statut +
          ")."
      );
    });

    loadSlots(false);
  }

  // Mes rendez-vous (tabs, cancel, reschedule, live refresh)
  const mesRdvPage = document.getElementById("mes-rdv-page");
  let refreshMesRdvFn = null;
  const reprogModal = document.getElementById("reprog-modal");

  if (mesRdvPage) {
    const rdvFeedback = document.getElementById("rdv-feedback");
    const listAVenir = document.getElementById("list-a-venir");
    const listHistorique = document.getElementById("list-historique");
    const countAVenir = document.getElementById("count-a-venir");
    const countHistorique = document.getElementById("count-historique");

    const reprogBackdrop = document.getElementById("reprog-backdrop");
    const reprogClose = document.getElementById("reprog-close");
    const reprogSubtitle = document.getElementById("reprog-subtitle");
    const reprogError = document.getElementById("reprog-error");
    const reprogDate = document.getElementById("reprog-date");
    const reprogSlots = document.getElementById("reprog-slots");
    const reprogConfirm = document.getElementById("reprog-confirm");

    let reprogState = { id: null, pediatreId: null, version: null, heure: null };

    // Tabs
    mesRdvPage.querySelectorAll(".tab-btn").forEach(function (tabBtn) {
      tabBtn.addEventListener("click", function () {
        const target = tabBtn.getAttribute("data-tab");
        mesRdvPage.querySelectorAll(".tab-btn").forEach(function (b) {
          b.classList.remove("active");
        });
        tabBtn.classList.add("active");
        document.getElementById("tab-a-venir").classList.toggle("hidden", target !== "a-venir");
        document.getElementById("tab-historique").classList.toggle("hidden", target !== "historique");
      });
    });

    function closeReprogModal() {
      if (reprogModal) reprogModal.classList.add("hidden");
      reprogState = { id: null, pediatreId: null, version: null, heure: null };
    }

    async function loadReprogSlots() {
      reprogSlots.replaceChildren();
      reprogState.heure = null;
      if (!reprogState.pediatreId || !reprogDate.value) return;

      const res = await apiFetch(
        "/api/creneaux?pediatre_id=" +
          encodeURIComponent(reprogState.pediatreId) +
          "&date=" +
          encodeURIComponent(reprogDate.value)
      );
      if (!res.ok) {
        const p = document.createElement("p");
        p.className = "muted";
        p.textContent = (res.data && res.data.message_fr) || "Erreur de chargement.";
        reprogSlots.appendChild(p);
        return;
      }
      const slots = (res.data && res.data.creneaux) || [];
      if (slots.length === 0) {
        const p = document.createElement("p");
        p.className = "muted";
        p.textContent = "Aucun créneau disponible à cette date.";
        reprogSlots.appendChild(p);
        return;
      }
      slots.forEach(function (h) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "slot-btn";
        btn.textContent = h;
        btn.addEventListener("click", function () {
          reprogSlots.querySelectorAll(".slot-btn").forEach(function (b) {
            b.classList.remove("selected");
          });
          btn.classList.add("selected");
          reprogState.heure = h;
          clearAlert(reprogError);
        });
        reprogSlots.appendChild(btn);
      });
    }

    if (reprogDate) reprogDate.addEventListener("change", loadReprogSlots);
    if (reprogClose) reprogClose.addEventListener("click", closeReprogModal);
    if (reprogBackdrop) reprogBackdrop.addEventListener("click", closeReprogModal);

    if (reprogConfirm) {
      reprogConfirm.addEventListener("click", async function () {
        if (!reprogState.heure) {
          setAlert(reprogError, "error", "Veuillez sélectionner un nouveau créneau.");
          return;
        }
        const res = await apiFetch("/api/rdv/" + reprogState.id + "/reprogrammer", {
          method: "POST",
          body: JSON.stringify({
            date: reprogDate.value,
            heure: reprogState.heure,
            version: reprogState.version,
          }),
        });
        if (!res.ok) {
          const msg = (res.data && res.data.message_fr) || "Impossible de reprogrammer.";
          setAlert(reprogError, "error", msg);
          if (res.status === 409) {
            await loadReprogSlots();
            await fetchAndRenderRdvs();
          }
          return;
        }
        closeReprogModal();
        setAlert(rdvFeedback, "success", "Rendez-vous reprogrammé avec succès.");
        await fetchAndRenderRdvs();
      });
    }

    function buildRdvCard(item, interactive) {
      const card = document.createElement("article");
      card.className = "rdv-card";
      card.setAttribute("data-rdv-id", String(item.id));

      const head = document.createElement("div");
      head.className = "rdv-card-head";
      const strong = document.createElement("strong");
      strong.textContent = item.date_fr + " à " + item.heure;
      const badge = document.createElement("span");
      badge.className = "badge badge-" + item.statut;
      badge.textContent = item.statut;
      head.appendChild(strong);
      head.appendChild(badge);
      card.appendChild(head);

      const fields = [
        ["Enfant : ", item.enfant_nom],
        ["Pédiatre : ", item.pediatre_nom],
        ["Motif : ", item.motif],
      ];
      fields.forEach(function (pair) {
        const p = document.createElement("p");
        const lbl = document.createElement("strong");
        lbl.textContent = pair[0];
        p.appendChild(lbl);
        p.appendChild(document.createTextNode(pair[1]));
        card.appendChild(p);
      });

      if (interactive) {
        const actions = document.createElement("div");
        actions.className = "rdv-card-actions";

        const btnReprog = document.createElement("button");
        btnReprog.type = "button";
        btnReprog.className = "btn btn-sm btn-outline btn-reprogram";
        btnReprog.textContent = "Reprogrammer";
        btnReprog.setAttribute("data-id", String(item.id));
        btnReprog.setAttribute("data-pediatre-id", String(item.pediatre_id));
        btnReprog.setAttribute("data-date", item.date);
        btnReprog.setAttribute("data-version", String(item.version));
        btnReprog.setAttribute("data-label", item.enfant_nom + " — " + item.pediatre_nom);

        const btnCancel = document.createElement("button");
        btnCancel.type = "button";
        btnCancel.className = "btn btn-sm btn-danger btn-cancel-rdv";
        btnCancel.textContent = "Annuler";
        btnCancel.setAttribute("data-id", String(item.id));
        btnCancel.setAttribute("data-version", String(item.version));

        actions.appendChild(btnReprog);
        actions.appendChild(btnCancel);
        card.appendChild(actions);
      }
      return card;
    }

    function bindRdvCardActions(root) {
      root.querySelectorAll(".btn-cancel-rdv").forEach(function (btn) {
        btn.addEventListener("click", async function () {
          const rdvId = btn.getAttribute("data-id");
          const version = Number(btn.getAttribute("data-version"));
          if (!window.confirm("Confirmer l'annulation du rendez-vous #" + rdvId + " ?")) {
            return;
          }
          const res = await apiFetch("/api/rdv/" + rdvId + "/annuler", {
            method: "POST",
            body: JSON.stringify({ version: version }),
          });
          if (!res.ok) {
            const msg = (res.data && res.data.message_fr) || "Annulation impossible.";
            setAlert(rdvFeedback, res.status === 409 ? "warning" : "error", msg);
            await fetchAndRenderRdvs();
            return;
          }
          setAlert(rdvFeedback, "success", "Rendez-vous #" + rdvId + " annulé.");
          await fetchAndRenderRdvs();
        });
      });

      root.querySelectorAll(".btn-reprogram").forEach(function (btn) {
        btn.addEventListener("click", function () {
          reprogState = {
            id: Number(btn.getAttribute("data-id")),
            pediatreId: Number(btn.getAttribute("data-pediatre-id")),
            version: Number(btn.getAttribute("data-version")),
            heure: null,
          };
          reprogSubtitle.textContent = btn.getAttribute("data-label") || "";
          reprogDate.value = btn.getAttribute("data-date") || "";
          clearAlert(reprogError);
          reprogModal.classList.remove("hidden");
          loadReprogSlots();
        });
      });
    }

    async function fetchAndRenderRdvs() {
      const res = await apiFetch("/api/mes-rdv");
      if (!res.ok || !res.data) return;

      const aVenir = res.data.a_venir || [];
      const hist = res.data.historique || [];
      countAVenir.textContent = String(aVenir.length);
      countHistorique.textContent = String(hist.length);

      listAVenir.replaceChildren();
      if (aVenir.length === 0) {
        const p = document.createElement("p");
        p.className = "muted";
        p.textContent = "Aucun rendez-vous à venir.";
        listAVenir.appendChild(p);
      } else {
        aVenir.forEach(function (item) {
          listAVenir.appendChild(buildRdvCard(item, true));
        });
        bindRdvCardActions(listAVenir);
      }

      listHistorique.replaceChildren();
      if (hist.length === 0) {
        const p = document.createElement("p");
        p.className = "muted";
        p.textContent = "Aucun rendez-vous dans l'historique.";
        listHistorique.appendChild(p);
      } else {
        hist.forEach(function (item) {
          listHistorique.appendChild(buildRdvCard(item, false));
        });
      }
    }

    bindRdvCardActions(mesRdvPage);
    refreshMesRdvFn = fetchAndRenderRdvs;
  }

  // Notifications page
  const notifPage = document.getElementById("notifications-page");
  let refreshNotifsFn = null;
  if (notifPage) {
    const notifListContainer = document.getElementById("notifications-list");
    const markAllBtn = document.getElementById("mark-all-read-btn");
    const pageUnreadEl = document.getElementById("page-unread-count");

    function bindMarkRead(root) {
      root.querySelectorAll(".mark-read-btn").forEach(function (btn) {
        btn.addEventListener("click", async function () {
          const notifId = btn.getAttribute("data-id");
          const res = await apiFetch("/api/notifications/" + notifId + "/lu", {
            method: "POST",
          });
          if (res.ok) {
            await refreshNotifsFn();
          }
        });
      });
    }

    if (markAllBtn) {
      markAllBtn.addEventListener("click", async function () {
        const res = await apiFetch("/api/notifications/lu-tout", { method: "POST" });
        if (res.ok) {
          await refreshNotifsFn();
        }
      });
    }

    refreshNotifsFn = async function () {
      const res = await apiFetch("/api/notifications");
      if (!res.ok || !res.data) return;
      const unreadCount = res.data.unread_count || 0;
      updateBell(unreadCount);
      if (pageUnreadEl) pageUnreadEl.textContent = String(unreadCount);

      const items = res.data.items || [];
      notifListContainer.replaceChildren();
      if (items.length === 0) {
        const p = document.createElement("p");
        p.className = "muted";
        p.textContent = "Aucune notification disponible.";
        notifListContainer.appendChild(p);
        return;
      }
      const ul = document.createElement("ul");
      ul.className = "notif-list";
      items.forEach(function (n) {
        const li = document.createElement("li");
        li.className = "notif-row" + (n.is_read ? "" : " unread");
        li.setAttribute("data-notif-id", String(n.id));

        const body = document.createElement("div");
        body.className = "notif-body";
        const p = document.createElement("p");
        p.textContent = n.message;
        const small = document.createElement("small");
        small.className = "muted";
        small.textContent = n.created_at.slice(0, 19).replace("T", " ") + " • " + n.type;
        body.appendChild(p);
        body.appendChild(small);

        const actions = document.createElement("div");
        actions.className = "notif-actions";
        if (!n.is_read) {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "btn btn-sm btn-primary mark-read-btn";
          btn.setAttribute("data-id", String(n.id));
          btn.textContent = "Marquer comme lu";
          actions.appendChild(btn);
        } else {
          const span = document.createElement("span");
          span.className = "badge badge-TERMINE";
          span.textContent = "Lu";
          actions.appendChild(span);
        }
        li.appendChild(body);
        li.appendChild(actions);
        ul.appendChild(li);
      });
      notifListContainer.appendChild(ul);
      bindMarkRead(notifListContainer);
    };

    bindMarkRead(notifPage);
  }

  // Live polling every 5 seconds when authenticated (after_id + sessionStorage)
  const isAuthenticated = document.body.getAttribute("data-authenticated") === "1";
  if (isAuthenticated) {
    const parentId = document.body.getAttribute("data-parent-id") || "0";
    const storageKey = "clinique_last_notif_id_" + parentId;
    let lastNotifId = null;
    try {
      const saved = window.sessionStorage.getItem(storageKey);
      if (saved !== null && saved !== "") {
        lastNotifId = Number(saved);
      }
    } catch (_e) {
      lastNotifId = null;
    }
    let lastToken = null;

    function persistLastNotifId(val) {
      lastNotifId = val;
      try {
        window.sessionStorage.setItem(storageKey, String(val));
      } catch (_e) {
        // ignore storage errors
      }
    }

    async function pollNotifications() {
      if (lastNotifId === null) {
        const initRes = await apiFetch("/api/notifications?after_id=0");
        if (initRes.status === 401) return false;
        if (initRes.ok && initRes.data) {
          updateBell(initRes.data.unread_count || 0);
          persistLastNotifId(initRes.data.last_id || 0);
        }
        return true;
      }

      const res = await apiFetch(
        "/api/notifications?after_id=" + encodeURIComponent(lastNotifId)
      );
      if (res.status === 401) return false;
      if (!res.ok || !res.data) return true;

      updateBell(res.data.unread_count || 0);
      const newItems = res.data.items || [];
      if (newItems.length > 0) {
        // Afficher dans l'ordre chronologique et mémoriser le plus grand ID
        newItems
          .slice()
          .reverse()
          .forEach(function (item) {
            showToast(item.message);
          });
        persistLastNotifId(res.data.last_id || lastNotifId);
        if (refreshNotifsFn) await refreshNotifsFn();
      }
      return true;
    }

    async function pollChanges() {
      if (reprogModal && !reprogModal.classList.contains("hidden")) {
        return;
      }
      const keepGoing = await pollNotifications();
      if (!keepGoing) return;

      const res = await apiFetch("/api/changes");
      if (!res.ok || !res.data) return;
      updateBell(res.data.unread_count || 0);

      if (lastToken === null) {
        lastToken = res.data.token;
        return;
      }
      if (res.data.token !== lastToken) {
        lastToken = res.data.token;
        if (refreshMesRdvFn) await refreshMesRdvFn();
        if (reloadBookingSlotsFn) reloadBookingSlotsFn();
      }
    }

    pollChanges();
    pollTimerId = setInterval(pollChanges, 5000);
  }
})();
