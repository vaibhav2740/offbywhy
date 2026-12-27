# OffByWhy Uploader

Uploads a video, with its title, description, tags and thumbnail, to the OffByWhy YouTube channel (`@OffByWhy`).
This guide sets it up on a new Mac. It uses `upload.py` from this repository.

## Rules for an AI agent doing this setup

- Never open, print, copy, upload or commit `client_secret.json` or any `token-*.json` file. Work with their paths only.
- Never ask the owner to paste a password, code, token, sign-in link or file contents into a chat.
- The owner does the Google sign-in and every step in Google Cloud.
- The sign-in command prints a sign-in link, so the owner runs it in their own Terminal, not the agent.
- Setup uploads nothing. Never upload or publish without the owner's approval of the exact title, file and visibility.
- Never commit anything from the credentials folder to this public repository.

## Files needed

| File | In this repository? | Where to get it |
|---|---|---|
| `upload.py` | Yes | This repository |
| `client_secret.json` | **No, secret** | Google Cloud (step 2) |
| `token-upload.json` | **No, secret** | Created by the sign-in (step 3). Do not copy it from another Mac |
| Video, `meta.json`, thumbnail | **No** | The owner, only when uploading |

You also need Python 3, internet access, a browser and the `offbywhy@gmail.com` account. No `sudo` or API key.

## 1. Download

On GitHub, choose **Code > Download ZIP** and unzip it in Downloads (folder `offbywhy-main`).

```
python3 --version    # if missing, install Python from python.org
mkdir -p ~/youtube-credentials
chmod 700 ~/youtube-credentials
cp ~/Downloads/offbywhy-main/upload.py ~/youtube-credentials/
```

## 2. Get the OAuth client file (owner)

The Google Cloud project already exists. Sign in at console.cloud.google.com with the account that owns it, then check:

- **APIs & Services > Library:** YouTube Data API v3 is enabled.
- **Google Auth Platform > Audience:** status is **In production**.
- **Google Auth Platform > Clients:** open the Desktop client and add a new client secret, then download the JSON.
  If you cannot, create a new client of type **Desktop app** and download its JSON.
  Leave the old secret enabled while another computer still uses it.

Then move it into place (use the exact file name if more than one matches):

```
mv ~/Downloads/client_secret*.json ~/youtube-credentials/client_secret.json
chmod 600 ~/youtube-credentials/client_secret.json
```

<details>
<summary>Only if the project no longer exists</summary>

1. Create a project and enable **YouTube Data API v3**.
2. **Google Auth Platform > Get started.** Audience: **External**.
3. **Branding:** app name `OffByWhy Uploader`, support and contact email `offbywhy@gmail.com`,
   home page `https://vaibhav2740.github.io/offbywhy/`, privacy policy
   `https://vaibhav2740.github.io/offbywhy/privacy.html`, authorized domain `vaibhav2740.github.io`. Save.
4. **Audience > Publish app.** In "Testing", the sign-in expires after 7 days.
5. **Clients > Create client > Desktop app > Download JSON.**
</details>

## 3. Install and sign in (owner runs the last command)

```
cd ~/youtube-credentials
python3 -m venv venv
venv/bin/pip install google-api-python-client google-auth-oauthlib
venv/bin/python upload.py login --credentials ~/youtube-credentials
```

In the browser choose `offbywhy@gmail.com` and the **OffByWhy** channel. At an "unverified app" warning click
**Advanced** and continue. Allow both permissions (upload videos, view the YouTube account).
Success prints `signed in` and the path of `token-upload.json`.

Check permissions without showing contents. Both lines should start with `-rw-------`:

```
ls -l ~/youtube-credentials/*.json
```

## 4. Uploading later (only after approval)

`meta.json`, kept next to the video:

```json
{
  "title": "TITLE",
  "description": "DESCRIPTION",
  "tags": ["tag one", "tag two"],
  "category": "28",
  "language": "en",
  "made_for_kids": false,
  "realistic_altered_or_synthetic": false
}
```

The last two entries are declarations to YouTube. Check they are true for each video.

```
cd ~/youtube-credentials
venv/bin/python upload.py check  --meta PATH/meta.json --video PATH/video.mp4 --thumbnail PATH/thumb.jpg   # offline
venv/bin/python upload.py upload --credentials ~/youtube-credentials --meta PATH/meta.json --video PATH/video.mp4 --thumbnail PATH/thumb.jpg
```

Uploads are **private** unless `--public` or `--publish-at 2027-01-05T18:30:00+05:30` is given.
To make an uploaded video public, use YouTube Studio, or run `login --for publish` once (a wider permission that
also allows editing and deleting) and then `publish --id VIDEOID --public`.
If a thumbnail is refused, check it in YouTube Studio on a computer.

## Problems

- **"sign-in needed" or permission no longer accepted:** run the login command again.
- **"this file was already uploaded":** a `.upload.json` record sits next to the video. Check YouTube Studio first.
- **Connection lost and the script gave up:** check Studio before retrying.

## Removing access from a computer

Delete `~/youtube-credentials`. To cancel the permission on every computer, remove the app at
https://myaccount.google.com/connections.
