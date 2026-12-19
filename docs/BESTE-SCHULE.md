# Import from beste.schule

For the admin of a Goldfish school server. The app *Schulserver* can take the classes,
teachers and pupils of the school from [beste.schule](https://beste.schule) instead of a
CSV file. The screenshots show a demo school with invented data.

**You need** a beste.schule account with the role *Schulleitung* or *Admin*. A normal
teacher account sees only its own classes; the app refuses it, because the import would
be incomplete and would treat everyone else as gone.

## Import

1. On the school server open *Schulserver*, page *Konten*, **Importieren**, then
   **beste.schule** at the top of the dialog.
2. If the dialog shows a field *Client-ID*, your school needs its own client first (see
   below); enter its number once, the app keeps it.
3. Click **Anmelden …**. The browser opens beste.schule. Sign in with the
   *Schulleitung* or *Admin* account.
4. beste.schule asks whether the client may access the account. Below it, only
   **Lesezugriff auf die API** may be listed. Click **Erlauben**.

   ![The permission request of beste.schule](img/beste-schule/5-erlauben.png)

5. The browser shows *Anmeldung erfolgreich*. Close it and go back to the app.

   ![The answer page of the school server](img/beste-schule/6-anmeldung-erfolgreich.png)

6. The app loads the data and shows the same preview as for a CSV file: the number of
   pupils, teachers, classes and groups, then who is new, who changed and who is no
   longer in beste.schule. Choose what happens to accounts that are no longer there
   (*behalten*, *sperren*, *löschen*) and click **Übernehmen**.

For the next import, for example at the start of a school year, start again at step 1.
The app recognises every person by the id beste.schule gives them: a person who was
renamed keeps account, username and files. A group is recognised by its id too: a class
that is renamed in beste.schule is renamed on the school server and keeps its folder.

**New school year.** In beste.schule every group belongs to one school year, so after the
year change all groups are new and last year's appear under *Gruppen, die nicht mehr in
der Quelle sind*, with the size of their folders and *löschen* already chosen, which
frees the space (the folders are kept for 30 days, then removed). A group you set to
*behalten* stays; if a new group has its name it is renamed, for example `5a alt`, and
the new `5a` starts with an empty folder. Groups made by hand or by a CSV file are never
in that list.

To withdraw the access later: in beste.schule, *Benutzerkonto*, *API*, *Autorisierte
Anwendungen*, **widerrufen**. The school server does not keep the access anyway (below).

## What is taken over, and what is not

- **Pupils** with first name, last name and their groups. The group beste.schule marks as
  main class (*Stammklasse*, meta group) becomes the class; every other group (course,
  learning group) becomes a group. A pupil without a main class gets no class.
- **Teachers** with first name, last name and the groups they teach.
- **Every group** of the current school year, each with its folder. Two groups whose
  names differ only by upper and lower case (for example `11bio1` and `11BIO1`) stay two
  groups; because folder names must differ by more than case, the folder of the one with
  capitals gets an underscore (`11BIO1_`), which the app shows next to the group.
- **Nothing else.** beste.schule also delivers phone numbers, e-mail addresses,
  birthdays and tags (for example notes on support or health). The school server drops
  them as soon as a page arrives; they are never stored or written to a log.
- **Usernames and first passwords** are made by the school server, as for a CSV import.

The sign-in runs in the root helper of the app, never in the app itself: the access
token stays in its memory only for the download, is never written to the disk or a log,
and the shared account `schule` cannot read it. The school server asks only for read
access (`api:read`).

## Only if the app asks for a Client-ID: create your own client

A Goldfish OS fork can put a shared client into `config/school.env`
(`BESTE_SCHULE_CLIENT_ID`); then the app does not ask. Otherwise every school creates
its own, once:

1. In beste.schule click your name at the top right, then **Benutzerkonto**.

   ![The user menu of beste.schule](img/beste-schule/1-benutzerkonto.png)

2. On the left choose **API**. Under *OAuth-Clients* click **Neuen Client erstellen**.

   ![The page API with the OAuth clients](img/beste-schule/2-api.png)

3. Fill in:
   - Name: for example `Goldfish OS Schulserver` (beste.schule shows it when asking for
     permission)
   - Redirect URL: `http://127.0.0.1/callback`, exactly like this, **without** a port
     number (beste.schule then accepts the free port the school server picks each time)
   - Tick **Proof Key for Code Exchange verwenden** (PKCE). Then there is no secret.

   ![Creating the client](img/beste-schule/3-client-erstellen.png)

4. Click **Erstellen**. Copy the number in the column *Client-ID* of the list into the
   field *Client-ID* of the app. The number is not a secret.

   ![The client in the list, with its Client-ID](img/beste-schule/4-client-id.png)

Do **not** use a *Personal Access Token* of the same page instead: it grants reading
and writing, is valid for a long time and must not be handed on.

## Technical notes

OAuth 2.0 authorization code flow with PKCE (S256) for a public client (RFC 7636) and a
loopback redirect on `127.0.0.1` with a free port (RFC 8252); `server/goldfish_bestschule.py`.
API calls (`https://beste.schule/api`, the public description is
`https://beste.schule/api.json`): `/me` (role and whether the account sees all groups),
`/school`, `/groups`, `/teachers`, `/group-teachers` and `/students?include=groups`
(100 pupils per page; every page is read). An access token that expires during the
download is renewed once with the refresh token. The accounts get the external id
`student:<id>` or `teacher:<id>`, the groups the id of the group, and the source
`beste.schule`. The VM test plays
beste.schule with a stand-in server (`.github/test-vm/beste-schule-standin.py`).
