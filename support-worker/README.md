# evp-help: the Worker behind "Få hjælp"

The app (through Home Assistant) sends a cleaned help package here; the Worker files it as an issue in a private
GitHub repo, with the package and the screenshot as files in `reports/<code>/`. The developer answers in the issue,
and the app shows the answer. The GitHub token is only here, as a secret.

## Set up (once)

1. A private repo, e.g. `Dinnsen/ev-planner-support`, with a label `help`.
2. A fine-grained token for that repo only: **Issues** and **Contents**, read and write.
3. Cloudflare → Workers & Pages → Create → Worker `evp-help`; paste `worker.js` into its editor and deploy.
4. The Worker's Settings → Variables and Secrets: secret `GITHUB_TOKEN`, text `REPO` = `Dinnsen/ev-planner-support`.
5. Storage & Databases → KV → create `EVP_LIMITS`; the Worker's Settings → Bindings → KV namespace, name `LIMITS`.
6. Open `https://evp-help.<account>.workers.dev/`: it answers `{"ok":true,"service":"evp-help"}`.

The Worker's URL goes into `HELP_ENDPOINT` in `custom_components/ev_household_planner/const.py`.

## What it does

- `POST /report` `{reference, key, bundle, image?, selftest?, full_log?}`: at most 4 MB; at most 5 an hour from one
  address and 60 an hour in all; a code that is taken gives 409 (the app makes a new one).
- `GET /reply?reference=EVP-7K3Q&key=…`: the issue's state and the answers of the repo's owner, members and
  collaborators. Only with the package's own key (its hash is in the issue, never the key).

To answer: write a comment in the issue. Close the issue when it is done.
