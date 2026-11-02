# Deploy Research Paper Mentor

This guide is for the teacher who owns the app. At the time of writing (Nov 2026), the linked service limits and setup pages were checked; check the linked page again when you deploy because free plans and menus can change.

You will put the code in a private GitHub repository, run it on Streamlit Community Cloud, use Google sign-in, save accounts and student work in Neon Postgres, and add students from the app's Admin page. The hosting services have free tiers. AI use is billed by DeepSeek or Anthropic according to the key used: either the student's own key or your owner key, subject to the monthly quota you set.

## 1. Create a private GitHub repository

Create an empty **private** repository on GitHub, then push this project to it. Before the push, check that private data is not tracked:

```bash
git status --short
git ls-files -- .env .streamlit/secrets.toml projects/ exports/
```

The second command should print nothing. `.env`, `.streamlit/secrets.toml`, `projects/`, and `exports/` are ignored by Git. Do not force-add them. Keep the GitHub repository private because it contains the app source.

## 2. Create the Neon Postgres database

At [Neon's pricing page](https://neon.com/pricing), create a free project and copy its connection string. It should look like `postgresql://…?sslmode=require`. The app accepts both `postgres://` and `postgresql://` URLs and changes either to SQLAlchemy's `postgresql+psycopg://` driver form itself; keep the `sslmode=require` query parameter.

The free-tier figures checked for this guide were 100 projects and 100 compute-unit hours per project per month. The pricing page listed 0.5 GB of database storage per project; [Neon announced a 1 GB increase in October 2026](https://neon.com/blog/neon-free-plan-1-gb-per-project), so check your project's displayed limit and the [pricing page](https://neon.com/pricing). Compute scales to zero while idle, so the first database request after idle can take longer. The app creates its tables on first start and records the schema version in `schema_meta`.

## 3. Create a Google OAuth client

In [Google Cloud Console](https://console.cloud.google.com/), create a project for this app.

1. Open **Google Auth Platform** (or the OAuth consent screen settings), select **External**, and enter the app name and your support email.
2. Request only the sign-in scopes `openid`, `email`, and `profile`.
3. Open **Clients** or **Credentials**, create an OAuth client ID, and choose **Web application**.
4. Add this exact authorized redirect URI, replacing the example host with your app URL:

   ```text
   https://<your-app>.streamlit.app/oauth2callback
   ```

   Do not add a trailing slash. [Google requires the redirect URI to match exactly](https://developers.google.com/identity/protocols/oauth2/web-server), including its scheme and path.

The OAuth app can stay in **Testing** for this app. Because it requests only the basic identity scopes `openid`, `email`, and `profile`, users do not need to be on a Google test-user list. Publishing it as **In production** is optional and may remove an unverified-app notice. Check [Google's production-readiness overview](https://developers.google.com/identity/protocols/oauth2/production-readiness/overview) at the time you deploy. The app's own Admin allow-list still decides who can use it.

## 4. Prepare the Streamlit secrets

Use the structure in `.streamlit/secrets.example.toml`. Replace each placeholder privately; never put the real secrets in GitHub. Generate a long cookie secret with:

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

Paste a block like this into the Streamlit app's **Secrets** field. Keep the quotes and table names. The optional key tables can be removed if you will not use owner or scholarly keys.

```toml
[deploy]
mode = "hosted"

[auth]
redirect_uri = "https://YOUR-APP.streamlit.app/oauth2callback"
cookie_secret = "PASTE_A_RANDOM_SECRET_HERE"
client_id = "YOUR_GOOGLE_CLIENT_ID"
client_secret = "YOUR_GOOGLE_CLIENT_SECRET"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"

[admin]
emails = ["teacher@example.edu"]

[database]
url = "postgresql://USER:PASSWORD@HOST/DATABASE?sslmode=require"

[llm_keys]
deepseek = "OPTIONAL_OWNER_DEEPSEEK_KEY"
anthropic = "OPTIONAL_OWNER_ANTHROPIC_KEY"

[scholar_keys]
openalex = "OPTIONAL_OPENALEX_KEY"
core = "OPTIONAL_CORE_KEY"
semantic_scholar = "OPTIONAL_SEMANTIC_SCHOLAR_KEY"
```

The redirect URI in this block must be the exact same URL entered in Google. Put your own email in `[admin].emails`; the first successful sign-in with that email becomes an administrator.

## 5. Deploy on Streamlit Community Cloud

At [Streamlit Community Cloud](https://share.streamlit.io/), sign in with GitHub and grant access to the private repository.

1. Choose **Create app** and select the private repository, branch `main`, and main file `app.py`.
2. Choose the app URL/subdomain. Use that URL to update the Google redirect URI and the `[auth].redirect_uri` secret.
3. Open **Advanced settings**. Choose Python 3.12 or any offered version at least 3.12; this project is tested with Python 3.12 and 3.14.
4. Paste the secrets block from step 4 and deploy.

At the time of writing, Community Cloud allows about 2.7 GB of memory, puts apps to sleep after 12 hours without traffic, and allows one private app per workspace. The first visitor after sleep may wait about a minute for it to wake. See [Manage your app](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app) and [Share your app](https://docs.streamlit.io/deploy/streamlit-community-cloud/share-your-app) for current details.

Choose who can open the Streamlit app before students use it. Apps deployed from a private repository are private to workspace developers by default, so students otherwise stop at Streamlit before reaching Google sign-in. In **Settings → Sharing**, choose one option:

- **Recommended: make the app public** (“This app is public and searchable” / anyone with the link). The app code stays in the private GitHub repository. Students open the app and sign in with Google; the app's Admin allow-list still decides who gets in.
- **Keep the app private:** invite each student's email as a viewer. Students sign in to Streamlit, then sign in with Google inside the app. This uses one private app per workspace.

## 6. Sign in as the first administrator

Open the app URL and sign in with one of the email addresses listed in `[admin].emails`. The Admin page should appear in the app navigation. If it does not, confirm the email spelling and check the app logs from **Manage app**.

## 7. Add students and choose their key policy

In **Admin → Users**, paste student email addresses into the bulk-add box. Choose a key policy and, if appropriate, an expiry date.

- **Student's own key:** each student enters their DeepSeek or Anthropic key in their browser session. The provider bills that student directly; the key is not saved to the database.
- **Your owner key:** the app uses the provider key stored in `[llm_keys]`. Set a monthly token quota for each student. The provider bills you, so choose a quota that fits your budget and tell students what it means.

You can change a student's policy or expiry later in the Users tab.

## 8. Smoke-test the deployed app before sharing it

Use a private browser window for the student checks. Confirm each item:

- An administrator can sign in and see the Admin page.
- In a private browser window, a listed student can reach the app's Google sign-in card, sign in, and reach Mentor.
- An account that is not on the list sees “Ask your teacher for access”.
- A chat reply works with each key policy you plan to offer.
- A student on a tiny owner-key quota sees the quota message after using it.
- Signing in from a second browser makes the first browser report that it is signed in on another device.
- **Admin → Usage** shows the calls.
- **Sessions → Sign out everywhere** signs the student out.
- The maintenance switch blocks student access.
- **Projects → View project** creates an entry in the Audit log.
- The app's sign-out control signs the user out of the app.

## 9. Everyday running

- Pushing a change to `main` redeploys the app.
- Use **Reboot** from the app's Cloud menu if it needs a restart; use **Manage app** to read logs.
- Use Neon backups and branches before risky database changes.
- To rotate a provider key, edit the Streamlit secrets; the app restarts with the new value.
- Update estimated provider prices in `config.toml` when pricing changes. This table affects the Admin cost estimate only; actual billing comes from the provider.

## 10. Troubleshooting

- **`redirect_uri_mismatch`:** make the Google authorized redirect URI and `[auth].redirect_uri` identical to the app URL plus `/oauth2callback`, with no trailing slash.
- **Sign-in loop:** check the OAuth client ID and secret. Keep `[auth].cookie_secret` stable; changing it invalidates existing sign-in cookies.
- **Google shows “access blocked”:** confirm the OAuth client and redirect URI. This app uses only `openid`, `email`, and `profile`; check that no extra scopes were added.
- **Students see a Streamlit “you do not have access” page:** in Settings → Sharing, make the app public or invite each student as a viewer.
- **Database error card:** check the Neon URL, username/password, database name, and `sslmode=require`. If Neon suspended or deleted the project, restore or resume it in Neon.
- **App asleep:** visit the app and wait for Community Cloud to wake it.
- **Quota exhausted:** raise that student's monthly token allowance in Admin → Users, or wait for the next month.
- **Google still appears signed in:** Google does not provide an end-session endpoint for this app. The app's sign-out button signs out of Research Paper Mentor, not Google. On a shared computer, close the browser after signing out.

## 11. Run locally

For local owner testing, use [`./run.sh`](README.md#setup-and-run) on Linux/macOS or `run.bat` on Windows. The README has the details.

## What we could not test before deploy

CI does not exercise live Google OAuth or a live Neon database. Step 8 is the hands-on test for those services.
