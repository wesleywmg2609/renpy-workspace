# Public patch catalogue

The site loads a public Google Drive folder on each visit and on **Refresh**. GitHub Pages serves the catalogue interface. Drive holds the published patches and optional metadata.

## Google Drive setup

1. Create or select a Google Cloud project. Under **APIs & Services → Library**, enable **Google Drive API**. Under **Credentials**, create an API key.
2. Apply both **Website** and **API** restrictions to the key. Allow the Pages origin, such as `https://OWNER.github.io/*`, or the actual custom domain. Browsers may send only the origin as the referrer, so a repository-path restriction can break requests. Restrict the key to **Google Drive API**. Browser-side keys are visible to every visitor. Keep OAuth tokens, service accounts, upload credentials, and other secrets out of all site files. [Google Cloud API key restrictions](https://docs.cloud.google.com/docs/authentication/api-keys)
3. Create a Drive folder for public patches. Share it with **Anyone with the link** as **Viewer**. Confirm that child folders and ZIP files are accessible and that viewer downloads are allowed. A Google Workspace administrator can restrict public sharing. [Drive sharing settings](https://support.google.com/drive/answer/7166529)
4. Copy the folder's share link. In a URL like `https://drive.google.com/drive/folders/ROOT_ID?resourcekey=RESOURCE_KEY`, copy `ROOT_ID` to `rootFolderId` and the optional `RESOURCE_KEY` to `rootResourceKey` in [website/config.mjs](../website/config.mjs). Set `apiKey` to the restricted public key. The client uses Drive API v3 to list children and passes resource keys for link-shared items. [Public folder queries](https://developers.google.com/workspace/drive/api/guides/search-files) · [Drive resource keys](https://developers.google.com/workspace/drive/api/guides/resource-keys)

## Folder layout and metadata

```text
RenPy Patches/
├── Eternum/
│   ├── metadata.json
│   ├── 0.8/
│   │   └── zh-cn.zip
│   └── 0.9/
│       ├── zh-cn.zip
│       └── zh-tw.zip
└── Eclipsis/
    └── 0.1/
        └── zh-cn.zip
```

Use a version folder beginning with a number or `v` followed by a number, such as `0.10`, `v1.2`, or `1.2-beta2`. Inside each version folder, use one ZIP per recognized language tag, such as `en.zip`, `zh-cn.zip`, or `pt-br.zip`. Use regular folders and files. Empty releases, shortcuts, and unrelated files are ignored.

Optional `metadata.json` files belong directly in a game folder. Use a regular UTF-8 JSON file of at most 64 KiB. Every field is optional. Use public HTTPS URLs for images and official game pages, and plain text for descriptions and installation instructions.

```json
{
  "coverImage": "https://example.org/cover.jpg",
  "description": "Short game description.",
  "officialUrl": "https://example.org/game",
  "installation": "Extract the patch into the matching game version."
}
```

## GitHub Pages

1. In the repository, open **Settings → Pages** and select **GitHub Actions** as the publishing source. [GitHub Pages settings](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
2. Commit and push the website configuration and workflow to `main`, or run **Deploy patch catalogue** manually from the default branch. If you rename the default branch, update the push trigger in [pages.yml](../.github/workflows/pages.yml).
3. Open the URL in the deployment summary and test discovery and a download in a signed-out browser. The workflow stages the six website files and the shared stylesheet. Paths in the staged HTML resolve under the repository's Pages URL.

To preview locally, stage into a new directory and serve it over HTTP. If testing Drive calls locally, add the local origin to the website restrictions of your test key.

```bash
python .github/prepare_pages.py temp/patch-catalogue
python -m http.server 8000 --bind 127.0.0.1 --directory temp/patch-catalogue
```

Open `http://127.0.0.1:8000/`.

## Publish, update, or remove a patch

Upload the ZIP manually to its game and version folder. To update a language ZIP, upload a new version of that file in Drive or replace it so only one file keeps that name. Move a patch out of the public folder or trash it to remove it from the catalogue. Reload the site or press **Refresh** to see changes once Drive lists them. Keep patch ZIPs in Drive and game releases, private reviews, and unpublished artifacts in the local workspace.

Available storage depends on the Drive account or organization. Drive can restrict downloads through sharing policy, traffic limits, or confirmation prompts. Anonymous visitors still need public download permission. Project and per-user API quotas apply. If discovery is rate limited, wait and retry and check quotas in Google Cloud. Verify that you have redistribution permission for every patch and any assets or game text it includes. [Drive API quotas and upload limits](https://developers.google.com/workspace/drive/api/guides/quotas)
