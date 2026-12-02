# 🔥 WiNet Stove – Home Assistant Integration

Integrazione non ufficiale, ancora in fase sperimentale, sviluppata e mantenuta dalla community.

Integrazione Home Assistant per stufe a pellet equipaggiate con modulo wi-fi smart **WiNet**
Supporta **connessione Locale e Cloud**.

---

## ✨ Funzionalità

- Accensione / Spegnimento stufa
- Impostazione potenza (1–5)
- Temperatura aria (mezzi gradi opzionali, da attivare nel wizard)
- Preset **A casa / Fuori casa** con temperature configurabili
- Temperatura acqua (opzionale)
- Sensori:
  - Stato stufa
  - Temperatura aria
  - Temperatura fumi
  - RPM estrattore
- Scritture **debounced** (protezione memoria interna)
- Wizard di configurazione semplice

---

## 🔧 Installazione (HACS)

1. HACS → Integrazioni → **Custom repository**
2. URL: https://github.com/stackoverfio/hass-winet
3. Categoria: **Integration**
4. Installa **WiNet Stove**
5. Riavvia Home Assistant
6. Aggiungi integrazione da **Impostazioni → Dispositivi**

Richiede Home Assistant 2024.11 o successivo.

### 🔁 Migrazione da `winet-ha`

Il repository è stato rinominato da `stackoverfio/winet-ha` a
`stackoverfio/hass-winet`. Se avevi installato la vecchia versione e HACS mostra
*"The winet directory belongs to stackoverfio/winet-ha"* oppure
*"There is no manifest.json at custom_components/None/manifest.json"*:

1. HACS → apri **WiNet Stove** (vecchio repository) → menu ⋮ → **Rimuovi**
2. HACS → menu ⋮ → **Custom repositories** → elimina `stackoverfio/winet-ha`
3. Se esiste ancora, cancella la cartella `config/custom_components/winet`
4. Aggiungi `https://github.com/stackoverfio/hass-winet` come **Integration** e installa **WiNet Stove**
5. Riavvia Home Assistant

La configurazione della stufa (voce in **Dispositivi e servizi**) resta: non
serve aggiungerla di nuovo.

<details>
<summary>English</summary>

The repository was renamed from `stackoverfio/winet-ha` to `stackoverfio/hass-winet`.
If HACS reports *"The winet directory belongs to stackoverfio/winet-ha"* or
*"There is no manifest.json at custom_components/None/manifest.json"*:

1. HACS → open **WiNet Stove** (old repository) → ⋮ menu → **Remove**
2. HACS → ⋮ menu → **Custom repositories** → delete `stackoverfio/winet-ha`
3. If it is still there, delete the `config/custom_components/winet` folder
4. Add `https://github.com/stackoverfio/hass-winet` as an **Integration** and install **WiNet Stove**
5. Restart Home Assistant

Your stove configuration (in **Devices & services**) is kept; you don't need to add it again.

</details>

---

## 🧭 Configurazione

### Modalità Locale
- Inserisci IP della stufa (es. `192.168.1.50`)
- Seleziona se la stufa è **ad acqua**

### Modalità Cloud
- Inserisci `stove_id`
- Intervallo di aggiornamento minimo 30 s (predefinito 60 s)

### Opzioni comuni
- **Mezzi gradi**: attivalo solo se la tua stufa accetta setpoint come 20,5 °C
- **Temperatura A casa / Fuori casa**: usate dai pulsanti preset (anche nelle automazioni)

Tutte le opzioni si possono cambiare in seguito da **Impostazioni → Dispositivi e servizi → WiNet → Configura**.

---

## Card per la dashboard

Dopo aver configurato WiNet, apri **Modifica dashboard → Aggiungi card** e cerca
**WiNet · Stufa a pellet**. La card si collega automaticamente alla prima stufa
disponibile e include un’illustrazione. Se hai più stufe, puoi selezionare quella
desiderata nell’editor. Nello stesso editor puoi specificare il percorso di una
foto già disponibile in Home Assistant.

In alto la card mostra stato e temperatura ambiente, con i pulsanti **A casa** e
**Fuori casa**; sotto ci sono setpoint, accensione e potenza. Fumi ed estrattore
si possono nascondere dall’editor.

La card viene caricata dall’integrazione e si aggiunge dalla dashboard. Non
serve incollare YAML, aggiungere risorse Lovelace o installare Mushroom.

## 🌡️ Note sulle temperature
Le stufe WiNet usano **mezzi gradi (0.5°C)**.  
L’integrazione converte automaticamente i valori.

---

## 🧑‍💻 Supporto
Questa è una integrazione **non ufficiale**.  
Segnalazioni e contributi sono benvenuti!

---

## 📜 Licenza
MIT

