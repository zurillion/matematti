# Note pubbliche

Sito statico generato dalle note in `notes/` e pubblicato su GitHub Pages.

## Come funziona

- In `notes/` ci sono **solo** le note da pubblicare (con le loro immagini). Nient'altro del vault entra nel repo.
- A ogni `git push` su `main`, la GitHub Action `.github/workflows/pages.yml` esegue `build.py` e pubblica il risultato.
- `build.py` genera un HTML per ogni nota, con l'indice delle cartelle a sinistra. L'aspetto è definito in `template.html` e `style.css`.

## Setup iniziale (una volta)

1. Crea il repo su GitHub e fai il push di questa cartella.
2. Nel repo vai in **Settings → Pages → Build and deployment → Source** e scegli **GitHub Actions**.
3. (Facoltativo) In **Settings → Secrets and variables → Actions → Variables** crea la variabile `SITE_TITLE` con il titolo del sito.

Il sito sarà su `https://<utente>.github.io/<repo>/`.

## Anteprima in locale

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python build.py --title "Le mie note"
python3 -m http.server -d _site 8000   # poi apri http://localhost:8000
```

Lo script stampa l'elenco delle pagine generate e dei link verso note non pubblicate.

## Regole per le note

- La nota `Home.md` (oppure `index.md`/`README.md`) nella radice di `notes/` diventa la home. Se manca, viene generato un elenco.
- Il titolo è `title:` nel frontmatter, altrimenti il nome del file.
- `publish: false` nel frontmatter esclude una nota anche se è nella cartella.
- Le immagini vengono pubblicate solo se una nota pubblicata le usa.
- I link `[[...]]` a note non presenti in `notes/` diventano testo grigio. Gli embed `![[nota]]` diventano un semplice link e il contenuto non viene mai incluso.

Sintassi supportata: wikilink (`[[Nota]]`, `[[Nota|alias]]`, `[[Nota#Titolo]]`), immagini (`![[img.png|400]]`), callout (`> [!tip]`), `==evidenziato==`, `%%commenti%%` (rimossi), tabelle, note a piè di pagina, checklist.
