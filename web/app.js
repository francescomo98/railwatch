(() => {
  const state = {
    isLocal: false,
    report: null,
    config: null,
    direction: "outbound", // outbound | return
    rfiScope: "corridor",  // corridor | region
  };

  const els = {
    profileTitle: document.getElementById("profileTitle"),
    generatedAt: document.getElementById("generatedAt"),
    modeBadge: document.getElementById("modeBadge"),
    refreshBtn: document.getElementById("refreshBtn"),
    settingsBtn: document.getElementById("settingsBtn"),
    statusBanner: document.getElementById("statusBanner"),
    statusHeading: document.getElementById("statusHeading"),
    statusSub: document.getElementById("statusSub"),
    sourcePills: document.getElementById("sourcePills"),
    alertReasonsBox: document.getElementById("alertReasonsBox"),
    routeSubtitle: document.getElementById("routeSubtitle"),
    tabOutbound: document.getElementById("tabOutbound"),
    tabReturn: document.getElementById("tabReturn"),
    targetTrainHero: document.getElementById("targetTrainHero"),
    routeErrorBox: document.getElementById("routeErrorBox"),
    trainsTableBody: document.getElementById("trainsTableBody"),
    strikesCounter: document.getElementById("strikesCounter"),
    strikesContainer: document.getElementById("strikesContainer"),
    rfiSubtitle: document.getElementById("rfiSubtitle"),
    rfiCorridorBtn: document.getElementById("rfiCorridorBtn"),
    rfiVenetoBtn: document.getElementById("rfiVenetoBtn"),
    rfiContainer: document.getElementById("rfiContainer"),
    linkVT: document.getElementById("linkVT"),
    linkRFI: document.getElementById("linkRFI"),
    linkMIT: document.getElementById("linkMIT"),
    linkGHA: document.getElementById("linkGHA"),
    settingsModal: document.getElementById("settingsModal"),
    closeModalBtn: document.getElementById("closeModalBtn"),
    settingsForm: document.getElementById("settingsForm"),
    cfgOriginSearch: document.getElementById("cfgOriginSearch"),
    searchStationBtn: document.getElementById("searchStationBtn"),
    stationResults: document.getElementById("stationResults"),
    cfgOriginId: document.getElementById("cfgOriginId"),
    cfgOriginName: document.getElementById("cfgOriginName"),
    cfgTargetTrain: document.getElementById("cfgTargetTrain"),
    cfgTargetTime: document.getElementById("cfgTargetTime"),
    cfgWarnMin: document.getElementById("cfgWarnMin"),
    cfgAlertMin: document.getElementById("cfgAlertMin"),
    cfgDestFilters: document.getElementById("cfgDestFilters"),
    cfgGithubRepo: document.getElementById("cfgGithubRepo"),
    cfgDashboardUrl: document.getElementById("cfgDashboardUrl"),
    settingsFeedback: document.getElementById("settingsFeedback"),
  };

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function statusBadgeHtml(train) {
    const map = {
      ON_TIME: "badge-ok",
      SCHEDULED: "badge-scheduled",
      DELAYED: "badge-warn",
      SEVERE_DELAY: "badge-alert",
      CANCELLED: "badge-alert",
    };
    const cls = map[train.status] || "badge-scheduled";
    return `<span class="badge ${cls}">${esc(train.status_label || train.status)}</span>`;
  }

  async function detectLocalMode() {
    try {
      const resp = await fetch("/api/health", { cache: "no-store" });
      if (resp.ok) {
        const data = await resp.json();
        if (data && data.ok) {
          state.isLocal = true;
          els.modeBadge.textContent = "Live Locale";
          els.settingsBtn.classList.remove("hidden");
          return;
        }
      }
    } catch (_) {
      // Modalità statica (GitHub Pages)
    }
    state.isLocal = false;
    els.modeBadge.textContent = "Snapshot Cloud";
    els.refreshBtn.textContent = "↻ Ricarica snapshot";
  }

  async function loadReport() {
    els.refreshBtn.disabled = true;
    const prevText = els.refreshBtn.textContent;
    els.refreshBtn.textContent = "Aggiornamento...";

    try {
      const url = state.isLocal
        ? "/api/report"
        : `./data/latest_report.json?t=${Date.now()}`;
      const resp = await fetch(url, { cache: "no-store" });
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status} su ${url}`);
      }
      state.report = await resp.json();
      render();
    } catch (err) {
      els.statusBanner.className = "status-banner status-alert";
      els.statusHeading.textContent = "Impossibile caricare il report";
      els.statusSub.textContent = String(err.message || err);
    } finally {
      els.refreshBtn.disabled = false;
      els.refreshBtn.textContent = prevText;
    }
  }

  function render() {
    const r = state.report;
    if (!r) return;

    els.profileTitle.textContent = r.profile_name || "RailWatch";
    els.generatedAt.textContent = `Ultimo controllo: ${r.generated_at_label || r.generated_at}`;

    // Banner semaforico
    const statusMap = {
      OK: {
        cls: "status-ok",
        head: "Circolazione regolare sull'andata",
        sub: "Nessun ritardo significativo, nessuna anomalia attiva sulla direttrice e nessuno sciopero oggi.",
      },
      WARN: {
        cls: "status-warn",
        head: "Attenzione — Segnalazioni o ritardi moderati",
        sub: "Verifica i dettagli qui sotto prima di partire.",
      },
      ALERT: {
        cls: "status-alert",
        head: "Criticità rilevata sulla rete o sulla tratta",
        sub: "Controlla subito ritardi, soppressioni, anomalie RFI o scioperi attivi.",
      },
    };
    const info = statusMap[r.overall_status] || statusMap.WARN;
    els.statusBanner.className = `status-banner ${info.cls}`;
    els.statusHeading.textContent = info.head;
    els.statusSub.textContent = info.sub;

    // Pillole salute fonti
    const niceName = {
      viaggiatreno_outbound: "ViaggiaTreno Andata",
      viaggiatreno_return: "ViaggiaTreno Ritorno",
      rfi: "RFI RSS",
      mit_strikes: "MIT Scioperi",
    };
    els.sourcePills.innerHTML = (r.sources || [])
      .map((s) => {
        const label = niceName[s.name] || s.name;
        const cls = s.ok ? "ok" : "err";
        const suffix = s.ok ? `${s.latency_ms} ms` : "OFFLINE";
        return `<span class="src-pill ${cls}" title="${esc(s.error || "OK")}">${s.ok ? "●" : "✕"} ${esc(label)} · ${esc(suffix)}</span>`;
      })
      .join("");

    // Motivi alert
    if (r.alert_reasons && r.alert_reasons.length > 0) {
      els.alertReasonsBox.classList.remove("hidden");
      els.alertReasonsBox.innerHTML =
        `<strong>Segnalazioni attive (attivano anche il check 06:30):</strong><ul>` +
        r.alert_reasons.map((x) => `<li>${esc(x)}</li>`).join("") +
        `</ul>`;
    } else {
      els.alertReasonsBox.classList.add("hidden");
    }

    // Link ufficiali
    if (r.links) {
      if (r.links.viaggiatreno) els.linkVT.href = r.links.viaggiatreno;
      if (r.links.rfi) els.linkRFI.href = r.links.rfi;
      if (r.links.mit_strikes) els.linkMIT.href = r.links.mit_strikes;
      if (r.links.github_actions) {
        els.linkGHA.href = r.links.github_actions;
        els.linkGHA.classList.remove("hidden");
      }
    }

    renderRoute();
    renderStrikes();
    renderRfi();
  }

  function renderRoute() {
    const r = state.report;
    const route = state.direction === "outbound" ? r.outbound : r.return_route;
    els.tabOutbound.classList.toggle("active", state.direction === "outbound");
    els.tabReturn.classList.toggle("active", state.direction === "return");

    if (!route) {
      els.routeSubtitle.textContent = "Tratta non configurata";
      els.targetTrainHero.classList.add("hidden");
      els.trainsTableBody.innerHTML =
        `<tr><td colspan="5" class="empty-cell">Nessun dato disponibile per questa direzione.</td></tr>`;
      return;
    }

    els.routeSubtitle.textContent = `${route.name} (Stazione ${route.origin_station_id})`;

    if (route.error) {
      els.routeErrorBox.classList.remove("hidden");
      els.routeErrorBox.textContent = `Errore ViaggiaTreno: ${route.error}`;
    } else {
      els.routeErrorBox.classList.add("hidden");
    }

    // Hero treno target (es. REG 3483 delle 06:54)
    if (route.target_train) {
      const t = route.target_train;
      const plat = t.platform_actual || t.platform_planned || "n.d.";
      els.targetTrainHero.classList.remove("hidden");
      els.targetTrainHero.innerHTML = `
        <div>
          <div class="target-hero-title">Il tuo treno monitorato</div>
          <div class="target-hero-main">${esc(t.scheduled_departure)} · ${esc(t.category)} ${esc(t.train_number)} → ${esc(t.destination)}</div>
          <div class="target-hero-meta">Binario: ${esc(plat)} · Partenza da ${esc(route.origin_station_name)}</div>
        </div>
        <div>${statusBadgeHtml(t)}</div>
      `;
    } else if (route.target_departure_time) {
      const nums = (route.target_train_numbers || []).join(", ");
      els.targetTrainHero.classList.remove("hidden");
      els.targetTrainHero.innerHTML = `
        <div>
          <div class="target-hero-title">Il tuo treno monitorato (${esc(route.target_departure_time)}${nums ? " · n. " + esc(nums) : ""})</div>
          <div class="target-hero-meta">Non ancora presente nel tabellone partenze dell'ora attuale (appare nella finestra mattutina). Qui sotto vedi le partenze live della direttrice.</div>
        </div>
        <div><span class="badge badge-scheduled">Fuori fascia oraria</span></div>
      `;
    } else {
      els.targetTrainHero.classList.add("hidden");
    }

    const trains = route.corridor_trains || [];
    if (trains.length === 0) {
      els.trainsTableBody.innerHTML =
        `<tr><td colspan="5" class="empty-cell">Nessun treno sulla direttrice nella finestra oraria corrente.</td></tr>`;
      return;
    }

    els.trainsTableBody.innerHTML = trains
      .map((t) => {
        const plat = t.platform_actual || t.platform_planned || "—";
        const rowCls = t.is_target ? "is-target-row" : "";
        const star = t.is_target ? "⭐ " : "";
        return `
          <tr class="${rowCls}">
            <td class="time-code">${esc(t.scheduled_departure)}</td>
            <td>${star}<strong>${esc(t.category)} ${esc(t.train_number)}</strong></td>
            <td>${esc(t.destination)}</td>
            <td>${esc(plat)}</td>
            <td>${statusBadgeHtml(t)}</td>
          </tr>
        `;
      })
      .join("");
  }

  function renderStrikes() {
    const r = state.report;
    const all = [
      ...(r.strikes_today || []),
      ...(r.strikes_tomorrow || []),
      ...(r.strikes_upcoming || []),
    ];
    els.strikesCounter.textContent = String(all.length);

    if (all.length === 0) {
      els.strikesContainer.innerHTML =
        `<div class="item-card sev-resolved">✅ Nessuno sciopero ferroviario o generale rilevato nei prossimi 7 giorni.</div>`;
      return;
    }

    const timingLabel = {
      ACTIVE_TODAY: { text: "OGGI", badge: "badge-alert", card: "timing-today" },
      STARTS_TOMORROW: { text: "DOMANI", badge: "badge-warn", card: "timing-tomorrow" },
      UPCOMING: { text: "IN ARRIVO", badge: "badge-info", card: "timing-upcoming" },
    };

    els.strikesContainer.innerHTML = all
      .map((s) => {
        const meta = timingLabel[s.timing] || timingLabel.UPCOMING;
        const eveBadge = s.starts_evening_before
          ? `<span class="badge badge-alert">⏰ Dalle 21:00 sera prima</span>`
          : "";
        return `
          <article class="item-card ${meta.card}">
            <div class="item-top">
              <strong>${esc(s.start_date)}${s.end_date && s.end_date !== s.start_date ? " → " + esc(s.end_date) : ""}</strong>
              <div>
                <span class="badge ${meta.badge}">${meta.text}</span>
                ${eveBadge}
              </div>
            </div>
            <div class="item-title">${esc(s.sector)} · ${esc(s.relevance)} (${esc(s.region)})</div>
            <div class="item-meta">Modalità: ${esc(s.modality)}</div>
            <div class="item-meta">Sindacati: ${esc(s.unions)}</div>
          </article>
        `;
      })
      .join("");
  }

  function renderRfi() {
    const r = state.report;
    const isCorridor = state.rfiScope === "corridor";
    els.rfiCorridorBtn.classList.toggle("active", isCorridor);
    els.rfiVenetoBtn.classList.toggle("active", !isCorridor);
    els.rfiSubtitle.textContent = isCorridor
      ? "Direttrice Verona–Vicenza–Padova–Venezia + avvisi generali Veneto"
      : "Tutti gli avvisi e aggiornamenti RFI della regione Veneto";

    const items = isCorridor
      ? r.rfi_corridor_alerts || []
      : r.rfi_region_alerts || [];

    if (items.length === 0) {
      els.rfiContainer.innerHTML =
        `<div class="item-card sev-resolved">✅ Nessuna anomalia o avviso RFI in questa vista.</div>`;
      return;
    }

    const sevBadge = {
      CRITICAL: { cls: "badge-alert", card: "sev-critical", txt: "CRITICO" },
      WARNING: { cls: "badge-warn", card: "sev-warning", txt: "RALLENTAMENTO" },
      INFO: { cls: "badge-info", card: "sev-info", txt: "AVVISO" },
      RESOLVED: { cls: "badge-ok", card: "sev-resolved", txt: "RISOLTO" },
    };

    els.rfiContainer.innerHTML = items
      .slice(0, 15)
      .map((it) => {
        const sm = sevBadge[it.severity] || sevBadge.INFO;
        const typeTag = it.feed_type === "update" ? "LIVE" : "PROGRAMMATO";
        const pub = it.published_at ? it.published_at.slice(0, 16).replace("T", " ") : "";
        return `
          <article class="item-card ${sm.card}">
            <div class="item-top">
              <div>
                <span class="badge ${sm.cls}">${sm.txt}</span>
                <span class="badge badge-scheduled">${typeTag}</span>
              </div>
              <span class="muted">${esc(pub)}</span>
            </div>
            <div class="item-title">
              <a href="${esc(it.link)}" target="_blank" rel="noopener">${esc(it.title)}</a>
            </div>
            <div class="item-meta">${esc(it.region)} · ${esc(it.matched_reason || "")}</div>
          </article>
        `;
      })
      .join("");
  }

  // --- Impostazioni locali ---
  async function openSettings() {
    els.settingsFeedback.textContent = "";
    els.stationResults.innerHTML = "";
    try {
      const resp = await fetch("/api/config", { cache: "no-store" });
      state.config = await resp.json();
      const out = state.config.outbound_route || {};
      const notif = state.config.notifications || {};
      els.cfgOriginId.value = out.origin_station_id || "";
      els.cfgOriginName.value = out.origin_station_name || "";
      els.cfgTargetTrain.value = (out.target_train_numbers || [])[0] || "";
      els.cfgTargetTime.value = out.target_departure_time || "";
      els.cfgWarnMin.value = out.delay_warn_min ?? 5;
      els.cfgAlertMin.value = out.delay_alert_min ?? 15;
      els.cfgDestFilters.value = (out.destination_filters || []).join(", ");
      els.cfgGithubRepo.value = notif.github_repo || "";
      els.cfgDashboardUrl.value = notif.dashboard_url || "";
      els.settingsModal.classList.remove("hidden");
    } catch (err) {
      alert("Impossibile caricare config.json: " + err.message);
    }
  }

  async function runStationSearch() {
    const q = els.cfgOriginSearch.value.trim();
    if (q.length < 2) return;
    els.stationResults.innerHTML = `<span class="muted">Ricerca...</span>`;
    try {
      const resp = await fetch(`/api/stations?q=${encodeURIComponent(q)}`);
      const data = await resp.json();
      const stations = data.stations || [];
      if (stations.length === 0) {
        els.stationResults.innerHTML = `<span class="muted">Nessuna stazione trovata.</span>`;
        return;
      }
      els.stationResults.innerHTML = stations
        .slice(0, 8)
        .map(
          (st) =>
            `<button type="button" class="station-chip" data-id="${esc(st.id)}" data-name="${esc(st.name)}">${esc(st.name)} (${esc(st.id)})</button>`
        )
        .join("");
    } catch (err) {
      els.stationResults.innerHTML = `<span class="muted">Errore ricerca: ${esc(err.message)}</span>`;
    }
  }

  // Event listeners
  els.refreshBtn.addEventListener("click", loadReport);
  els.tabOutbound.addEventListener("click", () => {
    state.direction = "outbound";
    renderRoute();
  });
  els.tabReturn.addEventListener("click", () => {
    state.direction = "return";
    renderRoute();
  });
  els.rfiCorridorBtn.addEventListener("click", () => {
    state.rfiScope = "corridor";
    renderRfi();
  });
  els.rfiVenetoBtn.addEventListener("click", () => {
    state.rfiScope = "region";
    renderRfi();
  });

  els.settingsBtn.addEventListener("click", openSettings);
  els.closeModalBtn.addEventListener("click", () => els.settingsModal.classList.add("hidden"));
  els.searchStationBtn.addEventListener("click", runStationSearch);
  els.stationResults.addEventListener("click", (e) => {
    const btn = e.target.closest(".station-chip");
    if (!btn) return;
    els.cfgOriginId.value = btn.dataset.id;
    els.cfgOriginName.value = btn.dataset.name;
  });

  els.settingsForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.config) return;
    const out = state.config.outbound_route;
    out.origin_station_id = els.cfgOriginId.value.trim();
    out.origin_station_name = els.cfgOriginName.value.trim();
    const tNum = parseInt(els.cfgTargetTrain.value, 10);
    out.target_train_numbers = Number.isFinite(tNum) ? [tNum] : [];
    out.target_departure_time = els.cfgTargetTime.value.trim();
    out.delay_warn_min = parseInt(els.cfgWarnMin.value, 10) || 5;
    out.delay_alert_min = parseInt(els.cfgAlertMin.value, 10) || 15;
    out.destination_filters = els.cfgDestFilters.value
      .split(",")
      .map((s) => s.trim().toUpperCase())
      .filter(Boolean);

    state.config.notifications = state.config.notifications || {};
    state.config.notifications.github_repo = els.cfgGithubRepo.value.trim();
    state.config.notifications.dashboard_url = els.cfgDashboardUrl.value.trim();

    els.settingsFeedback.textContent = "Salvataggio...";
    try {
      const resp = await fetch("/api/config", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(state.config),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      els.settingsFeedback.textContent = "Salvato! Aggiorno i dati...";
      await loadReport();
      setTimeout(() => els.settingsModal.classList.add("hidden"), 450);
    } catch (err) {
      els.settingsFeedback.textContent = "Errore salvataggio: " + err.message;
    }
  });

  // Avvio
  (async () => {
    await detectLocalMode();
    await loadReport();
  })();
})();
