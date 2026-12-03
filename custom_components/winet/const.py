DOMAIN = "winet"

CONF_MODE = "mode"
MODE_LOCAL = "local"
MODE_CLOUD = "cloud"

CONF_HOST = "host"         # per locale
CONF_STOVE_ID = "stove_id" # per cloud
CONF_SCAN_INTERVAL = "scan_interval"

CONF_HAS_WATER = "has_water"
DEFAULT_HAS_WATER = False

MIN_SCAN_INTERVAL = 1
DEFAULT_SCAN_INTERVAL = 15

# Il cloud fa 4 richieste per ciclo verso un server esterno: intervallo più largo.
MIN_SCAN_INTERVAL_CLOUD = 30
DEFAULT_SCAN_INTERVAL_CLOUD = 60

# Mezzi gradi: non tutte le stufe li supportano, si sceglie nel wizard.
CONF_HALF_DEGREES = "half_degrees"
DEFAULT_HALF_DEGREES = False

# Preset "A casa" / "Fuori casa" (°C).
CONF_HOME_TEMP = "home_temp"
CONF_AWAY_TEMP = "away_temp"
DEFAULT_HOME_TEMP = 21.0
DEFAULT_AWAY_TEMP = 16.0
# Attesa dopo l'ultimo +/- prima di inviare alla stufa (raggruppa i tocchi).
CONF_SEND_DELAY = "send_delay"
DEFAULT_SEND_DELAY = 1.0
MAX_SEND_DELAY = 5.0

MIN_AIR_TEMP = 5
MAX_AIR_TEMP = 40


def get_option(entry, key, default=None):
    """Valore dalle opzioni (modificabili) con ricaduta sui dati del wizard."""
    return entry.options.get(key, entry.data.get(key, default))


MANUFACTURER = "WiNet"
MODEL_LOCAL = "WiNet (Local API)"
MODEL_CLOUD = "WiNet (Cloud API)"
