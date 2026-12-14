# todo-planner · System

Goal planner annuale con un sistema di progressione in stile RPG (tema **System**): gli obiettivi dell'anno
vengono da una nota markdown, l'IA li pianifica mese per mese e settimana per settimana, e ogni attività fatta
dà XP, statistiche, livello e classe. Sostituisce il vecchio todo-planner (todo.txt + comando `todo`): i todo
aperti del vecchio file vengono importati una volta come todo di oggi.

## Avvio (Docker, sul PC)

```sh
cp .env.example .env      # TODO_TOKEN, VAULT_DIR, PLAYER_NAME, CLAUDE_CODE_OAUTH_TOKEN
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
effetto su tetti, livello massimo e classe, spunta di conferma, **backup automatico** e poi import. L'IA stima
per ogni obiettivo nome breve, complessità, statistiche, metrica, lavoro rimasto e il suo piano: gli step (quelli
della nota, con le loro date, più quelli che propone lei) con le **ore di lavoro concentrato**, le ore a settimana
delle abitudini (corsa, palestra…) e le dipendenze tra obiettivi.

## Piano di stagione

Dopo il primo import scegli la **difficoltà**, cioè il carico di ogni giorno (Settings › Difficulty per cambiarla):

| | attività al giorno | ore al giorno | riposo |
|---|---|---|---|
| Wanderer | 2–3 | ~2 | sabato e domenica |
| Hunter | 4–5 | ~4 | domenica |
| Brutal | 6–8 | ~6 | nessuno |

Poi il piano si fa in quest'ordine (`planner/season.py` per i conti, `planner/ai.py` per i testi):

1. il codice toglie dalle ore della settimana quelle delle abitudini;
2. il codice assegna il resto agli step, settimana per settimana fino a fine stagione: prima i P1, poi P2 e P3,
   a parità la data più vicina; un obiettivo aspetta quelli da cui dipende; un obiettivo prende al massimo metà
   delle ore della settimana se altri aspettano; segnala gli step che superano la loro data;
3. l'IA scrive una milestone per obiettivo e mese dentro le ore di quel mese;
4. per il mese in corso l'IA scrive le milestone settimanali e le attività della settimana; il codice controlla
   che i giorni non superino il limite di attività e lascia liberi quelli di riposo.

Il tutto arriva come una sola proposta. Nella Roadmap ogni obiettivo ha sotto la barra i suoi step: pieni quelli
della nota, tratteggiati quelli dell'IA, un rombo sulle date della nota (rosso se lo step la supera); il testo
compare passandoci sopra. Le card del piano mostrano le ore per obiettivo di ogni settimana e mese.

## Progressione

- Valore di un obiettivo `X = 1000 × priorità (P1 5, P2 3, P3 1) × complessità (1-3)`; ¼ se il traguardo è da definire.
- Obiettivi con metrica (patrimonio, tempi, peso, conteggi, serie): XP dal valore attuale, anche in discesa.
- Obiettivi senza metrica: XP delle attività in proporzione alla difficoltà stimata (1, 2, 3, 5, 8), congelati
  quando le spunti; le attività danno al massimo il 90%, il 10% arriva segnando l'obiettivo completato.
- Statistiche INT, STR, AGI, CHA, SPI con tetto calcolato dagli obiettivi; Finances dà solo livello.
  Livello massimo ⇔ tutti gli obiettivi completati. Classe pura o doppia dai tetti, rango I–V.
- L'oro è la metrica del patrimonio: si modifica cliccandolo nel pannello Status.

Il motore è in `planner/progression.py` e gli invarianti sono in `tests/test_progression.py`.

## Assistente, proposte, MCP

L'assistente (pulsante in basso a destra) legge obiettivi, giorni, settimane e roadmap e **propone** modifiche:
niente cambia finché non approvi la proposta (scheda Proposals). Le modifiche approvate si annullano dal Log.
Il piano di stagione arriva come proposta dopo la scelta della difficoltà (e dopo ogni import, se la difficoltà
c'è già); il 1° del mese arrivano le milestone settimanali del mese, la domenica sera le attività della settimana
dopo, entrambe con le ore ricalcolate dal lavoro fatto. Ripianificare si fa solo su richiesta, dalla chat o via
MCP (`request_plan` con scope season, month o week). I todo aggiunti a mano ricevono una proposta di
collegamento a un obiettivo, con la difficoltà.

Server MCP su `/mcp` (Streamable HTTP, `Authorization: Bearer <MCP_TOKEN o TODO_TOKEN>`), con gli stessi tool
della chat; quelli di scrittura creano proposte:

```sh
claude mcp add --transport http planner http://localhost:8095/mcp --header "Authorization: Bearer <token>"
```

## Backup

Ogni giorno alle 03:00, prima di ogni import e di ogni ripristino, e a mano da Settings; restano gli ultimi 30
(`/data/backups`). Il ripristino da Settings fa prima un backup dello stato attuale.

## API

Tutte con `Authorization: Bearer <TODO_TOKEN>` (tranne `/api/health`):

| | |
|---|---|
| `GET /api/status`, `/api/today`, `/api/week?start=`, `/api/roadmap`, `/api/goals` | viste |
| `POST /api/tasks` `{text, day?, goal_id?}` | todo (anche da scorciatoie del telefono) |
| `POST /api/tasks/{id}/done` `{done}` | spunta, restituisce il nuovo stato |
| `POST /api/goals/{id}/measure` `{value}`, `/complete` `{completed}`, `PATCH /span` | obiettivi |
| `POST /api/import/preview`, `/api/import/{id}/apply` `{confirm: true}` | import della nota |
| `GET /api/difficulty`, `POST /api/difficulty` `{mode, plan}` | difficoltà, con la data dei P1 per ognuna |
| `GET/POST /api/backups`, `POST /api/backups/{name}/restore` `{confirm: true}` | backup |
| `GET /api/proposals`, `POST /api/proposals/{id}/approve\|reject\|undo` | proposte |
| `GET/POST/DELETE /api/chat` | assistente |

## Sviluppo

```sh
python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest -q
```
