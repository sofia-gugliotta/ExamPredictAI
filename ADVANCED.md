# Advanced tools · guida all’editor dettagliato

Questa guida riguarda la vista opzionale Advanced tools. Il flusso principale aggiornato è descritto in README.md. I numeri dei test qui riportati documentano la versione precedente; il report attuale è data/test_results.json.

Un ambiente Streamlit per collegare **materiali didattici** ed **esami passati**, generare simulazioni pertinenti e analizzare le ricorrenze. L’interfaccia principale è in italiano. I dati restano sul Mac, salvo i brani inviati a OpenAI quando usi una funzione AI con consenso.

Le frequenze storiche e l’indice sperimentale **non sono probabilità affidabili di uscita all’esame**.

## Avvio sul Mac

Se stai già usando la versione precedente dalla stessa cartella, il codice è stato aggiornato. Nel Terminale dove gira l’app:

1. Premi **Control + C** per fermarla.
2. Esegui:

```bash
bash start.sh
```

Apri l’indirizzo indicato, normalmente `http://127.0.0.1:8501`. Lascia il Terminale aperto. Non inserire questi comandi nella console Python/IDLE.

Per un’installazione nuova, estrai lo ZIP, apri il Terminale nella cartella `exampredict-ai`, poi esegui `bash start.sh`. Servono Python 3.11/3.12 e Internet per la prima installazione. Su Windows apri `start.bat`.

Avvio manuale alternativo:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

## Le cinque sezioni

### 1 · Materiali didattici

Carica **solo slide, dispense e appunti**. Scegli il tipo di materiale prima dell’importazione. I PDF vengono indicizzati per pagina, in brani di massimo 2.500 caratteri; non vengono aggiunti alla raccolta degli esami. Puoi consultare il testo estratto e riaprire gli originali.

Formato supportato: PDF con testo selezionabile, massimo 25 MB / 150 pagine per documento. Per slide PPTX, documenti Word o appunti fotografati, esporta prima in PDF; le scansioni richiedono OCR esterno. La comprensione delle immagini non è inclusa.

### 2 · Esami passati

Carica **solo prove d’esame ed eventuali prove con soluzioni**. Qui vengono estratte domande, risposte, punti e pagine sorgenti. Le date YYYYMMDD nel nome del file sono recuperate automaticamente, ma vanno corrette se non corrispondono alla data reale. Sessione/appello è un’etichetta facoltativa esplicita, ad esempio `estiva` o `invernale`: non viene indovinata.

La revisione non è più obbligatoria per tutte le domande:

- `automatic`: nessuna anomalia rilevata, domanda utilizzabile per la pratica;
- `flagged`: possibile testo troppo breve, pagina illeggibile, caratteri danneggiati o figura/grafo non incluso; serve controllo;
- `manual`: domanda controllata e approvata da te.

Le soluzioni assenti o con diciture come “To be done” sono segnalate, ma non bloccano una domanda altrimenti leggibile. **Nessuna anomalia rilevata non significa estrazione o soluzione corretta**: formule, codice e immagini possono avere errori che questi controlli non riconoscono.

Il filtro mostra prima le domande segnalate. Puoi correggerle singolarmente oppure selezionare e approvare insieme quelle che hai verificato. I controlli non interpretano i grafi: aggiungi dati o archi mancanti al testo prima di approvare. Le approvazioni manuali sono mantenute nei ricontrolli locali; un nuovo passaggio AI richiede un nuovo controllo automatico.

Sono inclusi 10 esami di Algorithms and Data Structures come corpus di prova. La conversazione originale menzionava 16 PDF, ma soltanto 10 erano accessibili; gli altri sei non sono stati testati. Il pulsante di esempio importa nel corso attualmente selezionato: scegli quello corretto prima di usarlo.

### 3 · Programma del corso

Un unico elenco di argomenti collega entrambe le raccolte. Per ogni argomento puoi vedere pagine didattiche, numero di esami/domande e riferimenti per studiare.

All’inizio vengono proposte semplici parole frequenti: **non sono un programma semanticamente ricostruito**. Puoi modificarle con una riga per argomento:

```text
Grafi | graph, DFS, BFS, Kruskal, shortest path
Alberi | tree, BST, heap
Complessità | complexity, recurrence, asymptotic
```

La corrispondenza locale usa parole chiave, non embedding o comprensione semantica: inserisci anche sinonimi e termini usati nei materiali. “Salva programma e collega i documenti” ricalcola le etichette delle domande e dei brani; eventuali etichette personalizzate delle domande vengono quindi riassegnate.

Con una chiave API puoi usare **Costruisci programma dai materiali con AI**. Il modello riceve un campione di massimo 30 brani / 45.000 caratteri distribuiti fra documenti, propone argomenti e parole chiave, e deve citare gli ID dei brani forniti. La copertura del campione non garantisce la copertura dell’intero corso: aggiungi argomenti mancanti e controlla i collegamenti. Caricare un secondo documento non sostituisce automaticamente il programma che hai già impostato; ricalcolalo o aggiornalo quando serve.

### 4 · Pattern e priorità

L’analisi usa soltanto gli esami. Un argomento molto presente nelle slide non acquisisce per questo una maggiore frequenza d’esame.

Sono disponibili:

- frequenza per argomento e tipo di domanda;
- presenze/assenze rilevate per data, ultima presenza e numero di appelli caricati senza presenza;
- filtro su etichette di sessione/appello;
- ricerca esplorativa di alternanza fra date caricate e fra anni;
- indice sperimentale di priorità e confronto storico con la sola frequenza.

La frequenza percentuale è `esami distinti con argomento / tutti gli esami del corso × 100`. Comprende anche le domande segnalate; gli errori di estrazione ed etichettatura possono alterarla. Le percentuali di più argomenti non devono sommare a 100%. I PDF identici sono deduplicati nello stesso corso e nello stesso archivio; revisioni con byte diversi sono documenti distinti. Nella cronologia le prove dello stesso giorno sono raggruppate per non trattare versioni parallele come appelli successivi.

L’alternanza fra appelli richiede almeno sei date e una corrispondenza almeno dell’80%, con un miglioramento di almeno 15 punti percentuali rispetto alla scelta della classe maggioritaria. Si tratta di una regola esplorativa, senza test di significatività e soggetta a falsi segnali. “Appello successivo” significa successivo **fra quelli caricati**, non necessariamente fra tutti quelli reali. Le alternanze annuali richiedono almeno sei anni consecutivi rappresentati: un anno senza documenti non diventa un’assenza dell’argomento.

L’indice usa 75% frequenza globale + 25% frequenza delle ultime tre date. Quando viene rilevata un’alternanza, combina 70% di questo risultato con 30% dell’opposto dell’ultima presenza. La scala 0–100 è un **indice arbitrario e sperimentale**, non una probabilità calibrata. L’assenza da molto tempo non dà da sola un aumento del punteggio.

Il confronto storico usa finestre crescenti: prima almeno quattro date, poi gli argomenti della prova successiva come verifica. Il vocabolario e i punteggi della singola previsione usano soltanto le prove precedenti. Si confronta la recall dei primi K argomenti dell’indice con quella della sola frequenza. La tassonomia rimane quella attuale e può essere stata costruita sul corpus completo: questo è un controllo esplorativo, **non una valutazione prospettica indipendente**. Non valuta le domande esatte, non controlla cambi di docente/programma e non dimostra affidabilità futura. Se l’indice non supera la frequenza, viene detto esplicitamente.

### 5 · Simulazioni

Scegli argomenti, quantità per tipo, difficoltà, durata e lingua. I valori iniziali privilegiano il tipo prevalente nelle domande utilizzabili. Totale consentito: 1–20 quesiti.

Gli esami forniscono stile, struttura e difficoltà; i materiali forniscono i contenuti da insegnare. Se ci sono materiali, ogni domanda generata deve citare almeno un brano didattico e una domanda d’esame tra le fonti effettivamente inviate. I riferimenti sono consultabili con nome file e pagina/domanda. Citare una fonte non dimostra la correttezza della soluzione.

Il contesto di generazione comprende al massimo otto esempi per tipo richiesto, entro 50.000 caratteri, e fino a 16 brani didattici entro 22.000 caratteri. I brani sono selezionati con i collegamenti per argomento e distribuiti fra documenti; non viene inviato tutto il corso. Un tipo senza esempi può essere generalizzato dal modello usando gli altri esempi disponibili. Se nessun esempio è utilizzabile, o i materiali non hanno brani collegati agli argomenti selezionati, l’app segnala il problema. Senza materiali la pratica può essere generata solo dagli esami, con un avviso esplicito.

Sono verificati schema, mix, argomenti richiesti, difficoltà, durata e validità degli ID delle fonti. Non sono verificabili automaticamente la correttezza fattuale, la novità, la solvibilità o la difficoltà reale delle domande. Non c’è correzione automatica dei tuoi svolgimenti.

Esportazioni: Markdown, HTML stampabile (Stampa → Salva come PDF nel browser), JSON con soluzioni se attivate. Le soluzioni sono nascoste per impostazione iniziale. Le domande del corpus sono esportabili anche in CSV.

## Configurazione AI

Apri **Configurazione AI** nella barra laterale, inserisci la chiave nel campo protetto e abilita il consenso. In alternativa copia `.env.example` in `.env`:

```dotenv
OPENAI_API_KEY=la_tua_chiave
OPENAI_MODEL=gpt-5.4-mini
```

Il modello è modificabile: scegli un modello disponibile al tuo account con supporto a Responses e structured outputs. Il nome predefinito è un esempio configurabile, non una garanzia di accesso. Riferimento: [documentazione ufficiale OpenAI sugli output strutturati](https://developers.openai.com/api/docs/guides/structured-outputs).

Importazione, controlli, ricerca per parole chiave, grafici e analisi temporali non chiamano OpenAI. Programma AI, classificazione AI e generazione inviano i brani selezionati dopo consenso e possono comportare costi. La classificazione fa una chiamata per domanda riconosciuta; un PDF con formato non riconosciuto viene inviato come testo integrale solo se entro 65.000 caratteri. Documenti più lunghi vanno suddivisi. Le richieste hanno timeout, due tentativi aggiuntivi per errori di trasporto e `store=False`; quest’ultimo non è una promessa di assenza di ogni conservazione da parte del provider. I risultati con struttura o riferimenti invalidi vengono rifiutati.

Non condividere chiavi, file `.env`, o la cartella `local` con altre persone. Le soluzioni e il codice presenti nei documenti non vengono eseguiti.

## Salvataggio e backup

- `local/workspace.sqlite3`: testi estratti, metadati, programma e approvazioni; salvataggio automatico.
- `local/pdfs/`: originali importati. Il nome su disco è un hash per evitare nomi file non sicuri.
- La chiave API non entra nel database o nei backup.
- Il backup JSON nella barra laterale include testi e metadati, non i PDF originali. Per un backup completo copia l’intera cartella `local` mentre l’app è ferma.
- Il ripristino accetta anche i backup JSON della versione 1, ricontrolla automaticamente le domande e mantiene i documenti già presenti in caso di duplicato. Le approvazioni manuali importate non vengono considerate automaticamente affidabili.
- Ogni corso è distinto; lo stesso PDF può essere caricato in corsi differenti o in entrambi gli archivi quando intenzionale.
- Rimuovere un documento dalla relativa sezione rimuove anche l’originale locale. Se lo rimuovi dal corso, la simulazione corrente viene invalidata.

È un’applicazione locale a utente singolo: non ha login, sincronizzazione cloud o gestione di accessi concorrenti. Il server è avviato su localhost. La UI web si adatta alla larghezza dello schermo, ma l’accesso dal telefono non è configurato in questa consegna locale.

## Test e limiti della validazione

Dalla cartella del progetto:

```bash
.venv/bin/python scripts/run_tests.py
.venv/bin/python scripts/validate_corpus.py
```

Oppure, con l’ambiente attivo: `python -m pytest -q`.

I test comprendono parsing dei PDF, corpus reale, revisione selettiva, separazione dei ruoli e dei corsi, salvataggio, ricerca e collegamento dei materiali, fonti di generazione, pattern, assenza di dati futuri nel calcolo dei punteggi di backtest ed esportazioni. I test Streamlit AppTest operano in database temporanei separati dai tuoi dati.

Il corpus accessibile comprende 10 PDF, 88 pagine e 130 domande: 110 utilizzabili automaticamente e 20 segnalate dai controlli attuali. 105 blocchi di soluzione hanno testo non riconosciuto come segnaposto e 25 contengono segnaposti; la presenza di testo non certifica una soluzione completa/corretta. La suite finale ha superato **69 test, inclusi 7 test dell’interfaccia Streamlit, senza test saltati** nell’ambiente locale con Streamlit 1.66.1. I report effettivi sono in `data/corpus_report.json` e `data/test_results.json`. I test API usano risposte simulate: nessuna chiamata reale a pagamento o valutazione semantica delle simulazioni è stata effettuata.

Il parser locale riconosce intestazioni Exercise/Question/Problem/Esercizio/Domanda/Quesito seguite da un numero, e marcatori di soluzione/risposta su una riga dedicata. Per booklet separati o numerazioni diverse può servire l’estrazione AI o l’aggiunta manuale. Formule, tabelle, codice e diagrammi possono essere alterati: confronta con i PDF originali quando necessario.

## Architettura

```text
app.py                       Interfaccia, import separati e salvataggi
exampredict/models.py        Modelli di esami, materiali, argomenti e simulazioni
exampredict/extraction.py    Parsing PDF e domande/soluzioni
exampredict/materials.py     Brani per pagina, programma e collegamenti
exampredict/review.py        Controlli locali e revisione selettiva
exampredict/analysis.py      Classificazione semplice e frequenze
exampredict/patterns.py      Cronologia, alternanze, indice e confronto storico
exampredict/storage.py       Snapshot transazionali SQLite
exampredict/llm.py           Programma AI, analisi e generazione con fonti
exampredict/export.py        Markdown, HTML e CSV
scripts/                     Test e report del corpus
tests/                       Unit test e integrazione Streamlit
local/                       Dati personali (non incluso nello ZIP)
data/corpus/                 10 PDF di esempio accessibili
```

Problemi comuni: se compare “module not found”, avvia con `bash start.sh`; se la chiave non funziona, controlla modello, quota e consenso. Se il materiale non si collega, aggiungi sinonimi nel programma e salva di nuovo. Per riprendere dopo modifiche al codice, ferma con Control+C e riavvia; non cancellare `local` o `.venv`.


## Modello aggiornato il 6 novembre 2026

Il modello predefinito è ora **GPT-5.4 mini** (`gpt-5.4-mini`), verificato nella [documentazione ufficiale](https://developers.openai.com/api/docs/models/gpt-5.4-mini). Supporta Responses e structured outputs; le richieste usano esplicitamente `reasoning.effort=none`, supportato dal modello, per non attivare ragionamento aggiuntivo nel normale flusso. I modelli personalizzati mantengono i propri parametri predefiniti. Il limite per risposta rimane 16.000 token.

Un vecchio `OPENAI_MODEL=gpt-4.1-mini` nel file `.env` viene risolto automaticamente al nuovo predefinito senza leggere o modificare la chiave. I modelli personalizzati rimangono configurabili. La disponibilità effettiva sul singolo account deve essere verificata con una chiave e credito API; i test locali non fanno richieste a pagamento.

Prezzi standard verificati il 6 novembre 2026: **0,75 $ / milione di token in ingresso**, **4,50 $ / milione di token in uscita**, prima di eventuali tasse, maggiorazioni regionali o sconti. Esempio puramente indicativo: 25.000 token in ingresso + 8.000 in uscita = **0,05475 $**, circa 5–6 centesimi. Non è una misura del consumo effettivo dell’app. I costi precedentemente stimati per GPT-4.1 mini non si applicano al nuovo modello.
