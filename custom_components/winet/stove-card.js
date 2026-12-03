const ICON_URL = new URL("./icon.svg", import.meta.url).href;
const RETRY_MS = 10000;
const PRESET_HOLD_MS = 90000;

const STYLE = `
  winet-stove-card { display: block; }
  .winet-stack { display: flex; flex-direction: column; gap: var(--grid-card-gap, 8px); }
  .winet-header { display: flex; align-items: center; gap: 12px; padding: 12px 16px; }
  .winet-photo { display: block; width: 100%; max-height: 160px; object-fit: cover;
    border-radius: var(--ha-card-border-radius, 12px) var(--ha-card-border-radius, 12px) 0 0; }
  .winet-icon { flex: none; width: 40px; height: 40px; border-radius: 50%;
    display: flex; align-items: center; justify-content: center;
    background: rgba(var(--rgb-disabled-color, 189, 189, 189), 0.2); }
  .winet-icon span { width: 24px; height: 24px; background-color: var(--disabled-text-color, #9e9e9e);
    -webkit-mask: url("${ICON_URL}") center / contain no-repeat; mask: url("${ICON_URL}") center / contain no-repeat; }
  .winet-header.on .winet-icon { background: rgba(255, 129, 0, 0.2); }
  .winet-header.on .winet-icon span { background-color: var(--state-climate-heat-color, #ff8100); }
  .winet-info { flex: 1; min-width: 0; }
  .winet-name { font-weight: 500; font-size: 16px; color: var(--primary-text-color); }
  .winet-status { font-size: 13px; color: var(--secondary-text-color);
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .winet-temp { text-align: right; }
  .winet-temp b { display: block; font-size: 28px; font-weight: 400; line-height: 1.1; color: var(--primary-text-color); }
  .winet-temp small { font-size: 12px; color: var(--secondary-text-color); }
  .winet-presets { display: flex; gap: 8px; padding: 0 16px 12px; }
  .winet-presets[hidden] { display: none; }
  .winet-presets button { flex: 1; display: flex; align-items: center; justify-content: center; gap: 6px;
    min-height: 40px; padding: 0 12px; border: none; border-radius: 20px; cursor: pointer;
    font: inherit; font-size: 14px; color: var(--primary-text-color);
    background: rgba(var(--rgb-primary-text-color, 0, 0, 0), 0.06); }
  .winet-presets button.active { color: var(--text-primary-color, #fff);
    background: var(--state-climate-heat-color, #ff8100); }
  .winet-presets button[hidden] { display: none; }
  .winet-presets ha-icon { --mdc-icon-size: 18px; }
`;

function tile(entity, name, feature, extra = {}) {
  return entity && {
    type: "tile", entity, name, ...extra,
    ...(feature && { features: [{ type: "numeric-input", style: "buttons" }] }),
  };
}

function grid(cards) {
  const list = cards.filter(Boolean);
  if (!list.length) return null;
  return { type: "grid", columns: Math.min(list.length, 2), square: false, cards: list };
}

function controlsConfig(e, showDiagnostics) {
  const cards = [
    // Comando principale: setpoint a tutta larghezza con pulsanti +/-.
    tile(e.set_air_temp, "Temperatura desiderata", true),
    grid([
      tile(e.stove_switch, "Stufa", false, { tap_action: { action: "toggle" } }),
      tile(e.set_power, "Potenza", true),
    ]),
    grid([
      tile(e.water_temperature, "Acqua"),
      tile(e.set_water_temp, "Acqua desiderata", true),
    ]),
    showDiagnostics && grid([
      tile(e.flue_temperature, "Fumi"),
      tile(e.extractor_rpm, "Estrattore"),
    ]),
  ].filter(Boolean);
  return { type: "vertical-stack", cards };
}

function formatState(hass, entityId) {
  const stateObj = entityId && hass.states[entityId];
  if (!stateObj || ["unknown", "unavailable"].includes(stateObj.state)) return "—";
  return hass.formatEntityState ? hass.formatEntityState(stateObj) : stateObj.state;
}

function selectedStove(stoves, config) {
  if (config?.stove) return stoves.find(({ id }) => id === config.stove);
  if (config?.entity) {
    return stoves.find(({ entities }) => Object.values(entities).includes(config.entity));
  }
  return stoves[0];
}

class WiNetStoveCard extends HTMLElement {
  static getStubConfig() {
    return { type: "custom:winet-stove-card" };
  }

  static getConfigElement() {
    return document.createElement("winet-stove-card-editor");
  }

  setConfig(config) {
    this.config = config;
    this.stove = undefined;
    this.child = undefined;
    this.loading = undefined;
    this.failedAt = 0;
    this.replaceChildren();
    this.load();
  }

  set hass(hass) {
    this.homeAssistant = hass;
    if (this.child) {
      this.child.hass = hass;
      this.renderHeader();
    } else {
      this.load();
    }
  }

  async load() {
    const config = this.config;
    const hass = this.homeAssistant;
    if (!config || !hass || this.loading === config) return;
    // Dopo un errore riprova, ma non a ogni aggiornamento di stato.
    if (this.failedAt && Date.now() - this.failedAt < RETRY_MS) return;
    this.loading = config;

    try {
      const [stoves, helpers] = await Promise.all([
        hass.callWS({ type: "winet/stoves" }),
        window.loadCardHelpers(),
      ]);
      if (this.config !== config) return;
      const stove = selectedStove(stoves, config);
      if (!stove) {
        this.textContent = "Nessuna stufa WiNet disponibile.";
        this.loading = undefined;
        this.failedAt = Date.now();
        return;
      }
      this.stove = stove;
      this.build(helpers, stove, config);
    } catch (error) {
      if (this.config !== config) return;
      this.textContent = "Impossibile caricare la card WiNet.";
      this.loading = undefined;
      this.failedAt = Date.now();
    }
  }

  build(helpers, stove, config) {
    const style = document.createElement("style");
    style.textContent = STYLE;

    const header = document.createElement("ha-card");
    if (config.image) {
      const img = document.createElement("img");
      img.className = "winet-photo";
      img.src = config.image;
      img.alt = "";
      header.append(img);
    }
    const row = document.createElement("div");
    row.className = "winet-header";
    row.innerHTML = `
      <div class="winet-icon"><span></span></div>
      <div class="winet-info"><div class="winet-name"></div><div class="winet-status"></div></div>
      <div class="winet-temp"><b></b><small>ambiente</small></div>`;
    row.style.cursor = "pointer";
    row.addEventListener("click", () => this.moreInfo(stove.entities.status || stove.entities.stove_switch));

    // Pulsanti preset: impostano la temperatura configurata in Impostazioni.
    const presets = document.createElement("div");
    presets.className = "winet-presets";
    this.presetButtons = [
      ["preset_home", "mdi:home-thermometer", "A casa"],
      ["preset_away", "mdi:home-export-outline", "Fuori casa"],
    ].map(([key, icon, text]) => {
      const button = document.createElement("button");
      button.type = "button";
      button.innerHTML = `<ha-icon icon="${icon}"></ha-icon><span></span>`;
      button.dataset.text = text;
      button.addEventListener("click", () => {
        const entityId = stove.entities[key];
        if (!entityId) return;
        // Evidenzia subito il preset premuto e lo tiene acceso finché la stufa
        // non conferma, anche se nel frattempo il setpoint mostra il vecchio valore.
        const hass = this.homeAssistant;
        this.pressedPreset = {
          key,
          temp: Number(hass.states[entityId]?.attributes?.temperature),
          previous: parseFloat(hass.states[stove.entities.set_air_temp]?.state),
          until: Date.now() + PRESET_HOLD_MS,
        };
        this.renderHeader();
        hass.callService("button", "press", { entity_id: entityId });
      });
      presets.append(button);
      return { key, button };
    });
    header.append(row, presets);
    this.headerRow = row;
    this.presetRow = presets;

    this.child = helpers.createCardElement(
      controlsConfig(stove.entities, config.show_diagnostics !== false),
    );
    this.child.hass = this.homeAssistant;

    const stack = document.createElement("div");
    stack.className = "winet-stack";
    stack.append(header, this.child);
    this.replaceChildren(style, stack);
    this.renderHeader();
  }

  renderHeader() {
    const hass = this.homeAssistant;
    const row = this.headerRow;
    if (!hass || !row || !this.stove) return;
    const e = this.stove.entities;
    const isOn = hass.states[e.stove_switch]?.state === "on";
    row.classList.toggle("on", isOn);
    row.querySelector(".winet-name").textContent = this.config.name || this.stove.name;
    row.querySelector(".winet-status").textContent =
      e.status ? formatState(hass, e.status) : (isOn ? "Accesa" : "Spenta");
    row.querySelector(".winet-temp b").textContent = formatState(hass, e.air_temperature);

    const setpoint = parseFloat(hass.states[e.set_air_temp]?.state);
    const pressed = this.pressedPreset;
    // Il preset premuto resta attivo finché il setpoint è ancora il vecchio
    // valore (stufa che non ha ancora confermato); si libera quando la stufa
    // conferma, quando cambia per altri motivi o allo scadere del tempo.
    const holding = pressed && Date.now() < pressed.until
      && setpoint !== pressed.temp
      && (setpoint === pressed.previous || Number.isNaN(setpoint));
    if (pressed && !holding) this.pressedPreset = undefined;
    let visible = 0;
    for (const { key, button } of this.presetButtons || []) {
      const temp = hass.states[e[key]]?.attributes?.temperature;
      button.hidden = !e[key];
      if (!e[key]) continue;
      visible += 1;
      const tempText = temp == null ? "" : ` · ${String(temp).replace(".", ",")}°`;
      button.querySelector("span").textContent = button.dataset.text + tempText;
      const active = holding
        ? key === pressed.key
        : temp != null && setpoint === Number(temp);
      button.classList.toggle("active", active);
    }
    if (this.presetRow) this.presetRow.hidden = visible === 0;
  }

  moreInfo(entityId) {
    if (!entityId) return;
    this.dispatchEvent(new CustomEvent("hass-more-info", {
      detail: { entityId }, bubbles: true, composed: true,
    }));
  }

  getCardSize() {
    return 1 + (this.child?.getCardSize?.() ?? 5);
  }

  // Vista a sezioni: larghezza piena di una sezione, minimo metà.
  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }
}

class WiNetStoveCardEditor extends HTMLElement {
  constructor() {
    super();
    this.select = document.createElement("select");
    this.select.setAttribute("aria-label", "Stufa WiNet");
    this.select.addEventListener("change", () => this.update({ stove: this.select.value }));
    const label = document.createElement("label");
    label.append("Stufa WiNet ", this.select);

    this.image = document.createElement("input");
    this.image.type = "text";
    this.image.placeholder = "/local/stufa.jpg";
    this.image.addEventListener("change", () => this.update({ image: this.image.value.trim() }));
    const imageLabel = document.createElement("label");
    imageLabel.append("Foto (facoltativa) ", this.image);

    this.diagnostics = document.createElement("input");
    this.diagnostics.type = "checkbox";
    this.diagnostics.addEventListener("change", () =>
      this.update({ show_diagnostics: this.diagnostics.checked }));
    const diagLabel = document.createElement("label");
    diagLabel.append(this.diagnostics, " Mostra fumi ed estrattore");

    const fields = document.createElement("div");
    fields.style.cssText = "display:grid;gap:12px;padding:12px";
    fields.append(label, imageLabel, diagLabel);
    this.append(fields);
  }

  update(changes) {
    this.dispatchEvent(new CustomEvent("config-changed", {
      detail: { config: { ...this.config, ...changes } },
      bubbles: true,
      composed: true,
    }));
  }

  setConfig(config) {
    this.config = config;
    this.image.value = config.image || "";
    this.diagnostics.checked = config.show_diagnostics !== false;
    if (this.stoves) this.select.value = selectedStove(this.stoves, config)?.id || "";
  }

  set hass(hass) {
    if (this.connection === hass.connection) return;
    this.connection = hass.connection;
    hass.callWS({ type: "winet/stoves" }).then((stoves) => {
      this.stoves = stoves;
      this.select.replaceChildren(...stoves.map(({ id, name }) => new Option(name, id)));
      this.select.value = selectedStove(stoves, this.config)?.id || "";
    }).catch(() => {
      this.select.replaceChildren(new Option("Stufe WiNet non disponibili", ""));
    });
  }
}

customElements.define("winet-stove-card", WiNetStoveCard);
customElements.define("winet-stove-card-editor", WiNetStoveCardEditor);
window.customCards ??= [];
window.customCards.push({
  type: "winet-stove-card",
  name: "WiNet · Stufa a pellet",
  description: "Stato, temperature e comandi della stufa WiNet.",
  preview: true,
  getEntitySuggestion: (hass, entityId) => {
    if (!entityId.startsWith("switch.") || hass.entities?.[entityId]?.platform !== "winet") {
      return null;
    }
    return { config: { type: "custom:winet-stove-card", entity: entityId } };
  },
});
