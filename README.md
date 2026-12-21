# todo-planner · System

Goal planner annuale con un sistema di progressione in stile RPG (tema **System**): gli obiettivi dell'anno
vengono da una nota markdown, l'app calcola il piano fino a fine stagione, e ogni attività fatta
dà XP, statistiche, livello e classe. Sostituisce il vecchio todo-planner (todo.txt + comando `todo`): i todo
aperti del vecchio file vengono importati una volta come todo di oggi.

## Avvio (Docker, sul PC)

```sh
cp .env.example .env      # TODO_TOKEN, VAULT_DIR, PLAYER_NAME, AI_PROVIDER con la sua chiave
docker compose up -d --build
```

Container `todo-planner` sulla porta 8095, riparte da solo (`restart: unless-stopped`). Database SQLite e backup
nel volume `planner-data` (`/data`). La cartella della nota degli obiettivi
(`<VAULT_DIR>/20_Areas/Personale/00_Goals`) è montata **in sola lettura**: l'app non scrive mai la nota.

La PWA si apre su `http://<pc>:8095` (o dietro `tailscale serve` per HTTPS e notifiche push) e chiede il token
(`TODO_TOKEN`), che resta sul dispositivo.

## La nota degli obiettivi

- `## 2027 goals`: la stagione. Una nota con un anno nuovo apre una nuova stagione (livello da 1, storico tenuto).
- `### Categoria`: Career, Knowledge, Hobbies, Palestra, Corsa, Looksmaxxing, Vita sociale, Finances, Experiences…
- Un obiettivo è una riga con `[P1]`, `[P2]` o `[P3]`; i punti elenco che seguono sono i suoi passi. Il testo
  prima del primo obiettivo di una categoria (es. la situazione di partenza) è contesto per l'IA.

**Import** (Settings › Import from note…): anteprima di nuovi / modificati / rimossi (contatori cliccabili),
effetto su tetti, livello massimo e classe, spunta di conferma, **backup automatico** e poi import. L'IA valuta
solo le righe nuove o cambiate: nome breve, tipo, complessità, statistiche, ore o valori, date e dipendenze.

## I quattro tipi di obiettivo

| | cos'è | XP |
|---|---|---|
| Planned | ore di lavoro, divise in attività | 80% dalle ore fatte, 20% al completamento |
| Tracked | un valore da aggiornare (tempi, misure, patrimonio) | seguono il valore, anche in discesa |
| Challenge | la stessa cosa per N giorni, settimane o mesi, di fila o in totale | la parte di serie fatta |
| Checklist | pochi passi da spuntare | in parti uguali tra i passi |

Un obiettivo senza un numero o senza una scadenza finisce in **Goals › To fix**: lì c'è il testo proposto, si
corregge e con Check entra nel piano. La nota resta com'è.

## Piano

Il piano lo calcola il codice (`planner/season.py`, `planner/game.py`), senza IA: si rifà da solo a ogni modifica
e all'inizio di ogni giorno. La **difficoltà** è il carico di ogni giorno (Settings › Difficulty):

| | attività al giorno | ore al giorno | riposo |
|---|---|---|---|
| Steady | 2–3 | ~2 | sabato e domenica |
| Intense | 4–5 | ~4 | domenica |
| Brutal | 6–8 | ~6 | nessuno |

Le ore della settimana vanno prima ai P1, poi a P2 e P3, a parità alla scadenza più vicina; un obiettivo aspetta
quelli da cui dipende e non supera le sue ore massime a settimana. Da qui vengono le attività della settimana (il
nome dell'obiettivo e le ore), le milestone settimanali e la fine prevista di ogni obiettivo.

- **La settimana**: le ore di ogni obiettivo si decidono il lunedì, in numeri interi, e restano quelle fino a domenica. Un
  task non fatto passa al giorno dopo e si somma agli altri; si può spuntare anche in anticipo, da Week.
- **Start now** (pagina dell'obiettivo): lo inizia prima della data prevista, con ore già da questa settimana.
- **Today**: si scrivono le ore lavorate (vuoto = quelle previste) e si spunta. Un todo non dà XP finché non è
  collegato a un obiettivo con Elabora.
- **Roadmap**: Gantt (il centro di una barra la sposta, gli estremi cambiano inizio e fine: le ore si dividono tra le due
  date, prima degli altri obiettivi; in Edit, "Starts" e "Ends" vuoti ridanno la scelta al piano; per gli obiettivi
  senza ore la fine è la scadenza; di una challenge si sposta solo l'inizio) e Pert (trascinare dal pallino di un obiettivo a un
  altro li collega; clic su una linea e cestino per scollegarli; i cicli sono rifiutati).
- **Scadenza passata o ore finite**: l'obiettivo si ferma e chiede cosa fare (completare, aggiungere ore, nuova
  data, fallito). Le decisioni in sospeso e gli avvisi sono nella campanella.
- **Challenge**: i giorni si spuntano anche dopo, dalla pagina dell'obiettivo; Start over ricomincia la serie.

L'IA è Gemini (chiave API) o Claude Haiku (abbonamento, anche con due account), da scegliere in Settings › Assistant. Parte solo da un pulsante:
import, Add goal, Check e nuovo suggerimento in To fix, Elabora, "Estimate with AI" e la chat.

## Progressione

- Valore di un obiettivo `X = 1000 × priorità (P1 5, P2 3, P3 1) × complessità (1-3)`.
- Gli XP delle ore già fatte restano quando le ore stimate cambiano: si ridistribuisce solo la parte che manca.
- Statistiche INT, STR, AGI, CHA, SPI con tetto calcolato dagli obiettivi; Finances dà solo livello.
  Livello massimo ⇔ tutti gli obiettivi completati. Classe pura o doppia dai tetti, rango I–V.
- L'oro è il valore del patrimonio: si modifica cliccandolo nel pannello Status.

Il motore è in `planner/progression.py` e gli invarianti sono in `tests/test_progression.py`.

## Assistente, proposte, MCP

L'assistente (pulsante in basso a destra) legge obiettivi, giorni, settimane e roadmap e **propone** modifiche:
niente cambia finché non approvi la proposta (scheda Proposals). Le modifiche approvate si annullano dal Log.

Server MCP su `/mcp` (Streamable HTTP, `Authorization: Bearer <MCP_TOKEN o TODO_TOKEN>`), con gli stessi tool
della chat; quelli di scrittura creano proposte:

```sh
claude mcp add --transport http planner http://localhost:8095/mcp --header "Authorization: Bearer <token>"
```

## Obiettivi collegati a Health Tracker, LibreMeal ed Expense Tracker

In Edit, **Source** collega un obiettivo a un'altra app (via MCP, sola lettura, senza IA; `MCP_HEALTH_URL`,
`MCP_HEALTH_TOKEN`, e lo stesso con `MCP_LIBREMEAL_` e `MCP_EXPENSES_` in `.env`), letta ogni 15 minuti:

- Challenge a settimane o mesi: i km di corsa; il periodo si spunta da solo quando arriva ai km scelti.
- Tracked con un tempo: il miglior tempo su 1, 5 o 10 km.
- Challenge a settimane: gli allenamenti in palestra, o il punteggio dieta di LibreMeal (si valuta a settimana finita).
- Challenge a giorni: addormentarsi entro un'ora; conta il giorno del risveglio, anche con una notte inserita a mano.
- Tracked in kg: il peso (media di 7 giorni). Today lo chiede ogni settimana se manca la pesata.
- Tracked su un esercizio: il massimale stimato (Epley, serie fino a 12 ripetizioni) o il massimo di ripetizioni in una serie.
- Challenge a mesi: le spese del mese (affitto compreso, senza trasferimenti e investimenti). Il mese si spunta se resta
  nel limite, appena i movimenti importati arrivano al giorno 4 del mese dopo; i mesi arretrati si valutano tutti
  insieme, anche con un solo import a fine anno.

Quando raggiunge il traguardo l'obiettivo si completa da solo. Un obiettivo collegato non compare in Today, se non per decidere dopo un periodo saltato. Le sfide non collegate
chiedono la spunta ogni giorno, la domenica (settimane) o nei primi 7 giorni del mese dopo (mesi).

## Calendar

Scadenze, passi con data, inizi, check-in e i propri todo o eventi, con ora facoltativa. Il piano giornaliero non c'è. La
notifica del mattino elenca gli eventi di domani e quelli di oggi con un'ora. Gli obiettivi con un solo passo stanno nel
calendario e non nel Gantt.

## Passi

- Una challenge può avere anche dei passi: ognuno vale quanto l'intera serie, e finisce quando ci sono tutti.
- Una checklist con `chal: {"any": true}` è completa con un solo passo. I passi con un traguardo (`target`) avanzano con il
  loro valore e contano quando lo superano; gli XP seguono il più vicino.

## Aggiungere un obiettivo

Dalla nota (una riga nuova e poi import) o con **Add goal** in Goals: stesso controllo di To fix, stima dell'IA e
l'obiettivo entra nel piano. Resta solo nell'app: la nota non viene modificata e gli import non lo tolgono. Se poi
scrivi la stessa riga nella nota, diventa un obiettivo della nota.

## Eliminare un obiettivo

**Delete** nella pagina dell'obiettivo e in To fix, con conferma e Undo: l'obiettivo esce dalla stagione con i suoi XP.
La nota non viene modificata: finché la riga resta uguale l'import la salta ("deleted in the app"); se la cambi
torna come obiettivo nuovo.

## Progresso automatico

Il pulsante **Read my day** legge le tracce di un giorno e fa una sola richiesta all'IA: quali obiettivi sono andati avanti, cosa è stato fatto, quali todo sono finiti. Nessuna lettura parte da sola. I minuti li somma l'app, non l'IA.

- Fonti, in sola lettura, ognuna facoltativa: `TIME_DB` (database di Time Tracker), `AW_URL` (ActivityWatch), `CLAUDE_DIR` (chat di Claude Code), `PROJECTS_DIR` (commit), `LEETCODE_URL` (Leetcode Tracker), Health Tracker per i todo di corsa.
- All'IA arrivano solo i siti di lavoro noti (`WORK_SITES` in `planner/evidence.py`) e ciò che contiene una parola di un obiettivo. `PRIVATE_WORDS` aggiunge parole da non inviare mai.
- I dubbi diventano domande: una per attività, anche se torna in più giorni. La risposta è una regola per i giorni dopo.
- I percorsi delle fonti si montano, in sola lettura, in `docker-compose.override.yml` (non versionato).
- L'obiettivo collegato a Leetcode Tracker non conta le ore ma i passi, letti ogni minuto e senza IA: per ogni problema uno per ciascun intervallo di ripetizione raggiunto e uno quando è completato, con o senza aiuto. Un problema che torna indietro toglie i suoi passi e i suoi XP. Il task del giorno lo spunta solo il tracker, quando i passi aumentano.
- Le spunte fatte a mano vincono; un todo riaperto a mano non viene rispuntato.

## Backup

Ogni giorno alle 03:00, prima di ogni import e di ogni ripristino, e a mano da Settings; restano gli ultimi 30
(`/data/backups`). Il ripristino da Settings fa prima un backup dello stato attuale.

## API

Tutte con `Authorization: Bearer <TODO_TOKEN>` (tranne `/api/health`):

| | |
|---|---|
| `GET /api/status`, `/api/today`, `/api/week?start=`, `/api/roadmap`, `/api/goals`, `/api/goals/{id}`, `/api/notices` | viste |
| `POST /api/tasks` `{text, day?, goal_id?, hours?}` | todo (anche da scorciatoie del telefono) |
| `POST /api/tasks/{id}/done` `{done, hours?}`, `/link` `{goal_id, hours}`, `/suggest` | spunta, collega a un obiettivo |
| `POST /api/goals` `{text, category, priority, type, deadline?}` | obiettivo nuovo, fuori dalla nota |
| `PATCH/DELETE /api/goals/{id}`, `POST /api/goals/{id}/preview` | modifica, eliminazione, effetto di una modifica |
| `POST /api/goals/{id}/measure` `{value}`, `/tick` `{period, done}`, `/check` `{index, done}`, `/deps` `{dep, on}` | valori, giorni, passi, dipendenze |
| `POST /api/goals/{id}/complete`, `/fail`, `/restart`, `/reopen` `{hours, deadline}`, `/undo` | decisioni |
| `POST /api/fix/check` `{items}`, `/api/fix/{id}/suggest`, `/draft`, `/undo` | obiettivi da sistemare |
| `POST /api/import/preview`, `/api/import/{id}/apply` `{confirm: true}` | import della nota |
| `GET /api/difficulty`, `POST /api/difficulty` `{mode}` | difficoltà, con la data dei P1 per ognuna |
| `GET/POST /api/backups`, `POST /api/backups/{name}/restore` `{confirm: true}` | backup |
| `GET /api/proposals`, `POST /api/proposals/{id}/approve\|reject\|undo` | proposte |
| `GET/POST/DELETE /api/chat` | assistente |

## Sviluppo

```sh
python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest -q
```
