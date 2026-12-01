# 🚆 RailWatch — Verona Porta Nuova ⇄ Padova

App leggera e gratuita (Python stdlib pura + Web App PWA + GitHub Actions) per monitorare **ritardi in tempo reale, soppressioni, anomalie RFI e scioperi ferroviari** sul collegamento **Verona Porta Nuova (`S02430`) ⇄ Padova (`S02581`)**, con focus sul tuo **`REG 3483` delle 06:54**.

---

## Cosa fa automaticamente

- **Mercoledì e Giovedì ~06:05–06:15 (`Europe/Rome`)**: invia su Telegram il **riepilogo mattutino fisso** (stato semaforico, `REG 3483`, 2 treni precedenti come termometro di linea, 1° treno successivo come alternativa, anomalie RFI direttrice Verona–Vicenza–Padova–Venezia e scioperi MIT).
- **Mercoledì e Giovedì ~06:30 (`Europe/Rome`)**: esegue un **check di sicurezza** prima che tu esca di casa alle 06:40 e ti scrive su Telegram **solo se** rileva ritardi `≥ 5 min`, soppressioni, anomalie RFI attive sulla direttrice, scioperi in corso oggi o fonti offline.
- **Martedì e Mercoledì ~19:30 (`Europe/Rome`)**: invia un **promemoria serale** **solo se** per il giorno dopo (o già dalle 21:00 della sera stessa) è previsto uno sciopero ferroviario o generale con impatto sui treni.
- **Dashboard Web / PWA**: visualizza lo stato completo con switch **Andata / Ritorno** (`Verona PN → Padova` / `Padova → Verona PN`) e toggle RFI (**Direttrice** / **Tutto il Veneto**).

---

## 1. Avvio rapido in locale (Windows)

Non serve installare pacchetti esterni (usa solo la standard library di Python 3.10+).

1. Fai doppio click su **`start_local.bat`** oppure esegui da terminale:
   ```powershell
   python -m railwatch.server --port 8080 --open
   ```
2. Si aprirà la Dashboard in modalità **Live Locale** su `http://127.0.0.1:8080`, con pulsante **Aggiorna** in tempo reale e pannello **Impostazioni** (con ricerca stazioni ViaggiaTreno).

---

## 2. Configurazione Bot Telegram (2 minuti)

1. Apri Telegram, cerca **`@BotFather`** e invia `/newbot`.
2. Scegli nome e username del bot: BotFather ti darà un **`TELEGRAM_BOT_TOKEN`** (es. `123456789:AA...`).
3. Apri la chat con il tuo nuovo bot e premi **Avvia** (`/start`).
4. Apri nel browser (sostituendo `<TOKEN>`):
   ```text
   https://api.telegram.org/bot<TOKEN>/getUpdates
   ```
   Copia il numero dentro `"chat":{"id": 123456789}` → quello è il tuo **`TELEGRAM_CHAT_ID`**.
5. Per testare subito in locale, copia `.env.example` in `.env`, inserisci token e chat ID e lancia:
   ```powershell
   python -m railwatch.cli --test-telegram
   ```

---

## 3. Attivazione gratuita su GitHub (funziona a PC spento)

1. Crea un nuovo repository su GitHub (es. `railwatch`, va bene anche privato; per GitHub Pages con account Free è consigliato pubblico).
2. Carica tutti i file di questa cartella sul branch `main` (assicurati che `.env` **non** venga caricato: è già escluso in `.gitignore`).
3. Su GitHub vai in **Settings → Secrets and variables → Actions → New repository secret** e aggiungi:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
4. Per attivare la Dashboard web su smartphone vai in **Settings → Pages → Build and deployment → Source** e seleziona **GitHub Actions**.
5. *(Opzionale)* Inserisci il tuo `github_repo` (es. `tuoutente/railwatch`) e il tuo `dashboard_url` (es. `https://tuoutente.github.io/railwatch/`) in `config.json` per avere i link diretti dentro i messaggi Telegram.
6. Vai nella tab **Actions → RailWatch Morning Check → Run workflow** per fare un test immediato dal cloud!

---

## Comandi CLI utili

```powershell
# Anteprima dry-run (scarica dati live reali ma non invia messaggi)
python -m railwatch.cli --mode morning --dry-run
python -m railwatch.cli --mode morning_alert_only --dry-run
python -m railwatch.cli --mode evening_strikes --dry-run

# Aggiorna solo lo snapshot JSON della dashboard
python -m railwatch.cli --mode snapshot

# Esegue la suite di test automatici
python -m unittest discover -s tests -v
```
