# keellinux.org

The project site: ten static pages in English, the same pages in six more
languages, one stylesheet, four small scripts and the brand assets. The
public VM serves a checkout of `main` that a timer updates with
`git pull` (keel-site-pull in the apt repository, infra/public-host); it does
not build anything, so what is in the repository is what the browser gets.

| Path | What it is |
|------|------------|
| `index.html` | the home page, also served at `www` |
| `start.html` | the quick start: an image of the stable channel, the first boot, admin access through WireGuard, the instance file, the cloud modes, and coming from TurnKey |
| `appliances.html` | the images of the stable channel (release 2026-12-08) and of the testing channel (release 2026-12-11), how they were tested, and how to download and check one |
| `architecture.html` | composition, overlays, appliances, the manifest, the spec, IPv6-first, layers and upgrades |
| `security.html` | keys and identity, the request pipeline, what each installation mode enables, exposure classes |
| `cloud.html` | installation modes, the mesh, the registry, failover, replication, backup and monitoring |
| `packages.html` | the Debian stable base, the Keel channel, the package names, and work with Debian |
| `community.html` | the mailing lists (coming soon), an account on git.pop.coop, defect and security reports, contributions, the code of conduct, testers |
| `roadmap.html` | a copy of the roadmap, tracker#46, phase by phase |
| `guidelines.html` | how the organization works, and the mark |
| `style.css` | the whole stylesheet, light and dark |
| `assets/js/site.js` | theme toggle, menu, scroll reveal, the mail links, and the loader of the modules below |
| `assets/js/mesh.js`, `pipeline.js`, `terminal.js` | the hero's mesh, the request pipeline and the terminal replay; each loads only when its element comes into view |
| `assets/` | the mark in its variants and the social card |
| `pt-br/`, `es/`, `zh-cn/`, `fr/`, `ru/`, `ar/` | the pages in each language, made by `tools/i18n.py`; do not edit them |
| `po/` | the gettext template `keellinux.pot`, one PO file for each language, and `REVIEWED` |
| `tools/i18n.py` | makes the template from the English pages, and the pages of each language from the PO files |
| `tools/sitecheck.py` | the checks a build step would have done |
| `tests/` | one test per rule, ending with the site itself |

Every page works without JavaScript, and the animations stop under
`prefers-reduced-motion`. Nothing is loaded from another origin but the
Plausible analytics script.

## The check

```
python3 tools/sitecheck.py .
```

It exits 0 when the site is sound and 1 with one line per finding: an
internal link that resolves to nothing, a fragment naming an id that is not
there, a referenced asset that is missing, an asset no page references, an
external link that is not https, a page without a language, a title,
exactly one h1, a description or the social tags, a resource loaded from
another origin than the analytics one (in a page or in a stylesheet), and
copy that names a commercial offer, a customer or a city, or has an em
dash. No page and no PO file holds a mail address in plain text or a
`mailto:` link, because an address harvester reads the source. A page
writes the address as
`<span class="email" dir="ltr" data-user="USER" data-domain="DOMAIN">USER [at] DOMAIN</span>`.
With JavaScript, `assets/js/site.js` puts the address together and makes
a mailto link. Without JavaScript, the reader sees `USER [at] DOMAIN`.
`dir="ltr"` keeps the address left to right on the Arabic pages. A reference to `https://keellinux.org/` is checked as a path in the
tree. A reference to the root of an application page,
`https://keellinux.org/apps/NAME/`, is not checked: the public VM serves it
from the `pages` branch of `keel-NAME` (decision 0077), not from this tree. The gate `python / coverage` runs the same checks on every pull
request and is required on `main`.

## Languages

English is the source. The pages at the root are the English pages, and an
author edits only them. Each other language has its own directory:
`/pt-br/`, `/es/`, `/zh-cn/`, `/fr/`, `/ru/` and `/ar/`. The nginx of the
public VM serves them as plain directories (`try_files $uri $uri/
$uri.html`, `index index.html`), so no server change is needed. No page
sends a reader to another language by the browser language: the menu in the
header lets the reader choose, and each name is in its own language.

### The tool, and why

The translations are gettext PO files, the format that Debian and its
translators use. The first choice was po4a, the tool that Debian uses for
its documentation. It does not fit these pages:

- its XML parser stops at HTML5 attributes with no value, such as
  `data-reveal` and `hidden`, so every page would have to change to XHTML;
- it gives the inline scripts and the `lang` value to the translator as
  messages, and it puts the whole start tag of a link, with its classes, in
  a message;
- it cannot add what a translated page needs: `lang` and `dir`, the hreflang
  links, the language menu, the notice, and `../` before each asset of a page
  one directory down.

So `tools/i18n.py` does the work with the Python standard library only, in
the same model: a template, a PO file for each language, and pages made from
them. The PO files are standard: `msgfmt --check` accepts them, `msgmerge`
can update them, and a web translation tool such as Weblate can read and
write them later. The CI installs `gettext` only for the `msgfmt` test.

### The workflow

```
editor index.html                 # change the English page
python3 tools/i18n.py extract     # update po/keellinux.pot and po/*.po
editor po/pt_BR.po                # translate the new messages
python3 tools/i18n.py build       # write the pages of every language
python3 tools/sitecheck.py .      # check the site, the PO files and the pages
```

`extract` keeps each translation whose English message did not change, and
gives a new or changed message an empty translation. A page shows the
English text for a message that has no translation, or a fuzzy one. To keep a
near translation as a fuzzy suggestion, run `msgmerge --update po/LANG.po
po/keellinux.pot` before `build`.

A volunteer translates in a plain pull request: edit `po/LANG.po`, run
`build`, and commit the PO file and the pages. The gate fails when a page on
disk is not the page that the tool makes.

What is a message: the text of a block (a paragraph, a list item, a table
cell, a heading) with its inline markup kept as HTML, and the copy in `alt`,
`title`, `aria-label`, `data-label-*` and the description meta tags. A
translation keeps the tags, the links, the `<code>` content and the
entities of its message; the check reports a translation that changes
them. The content of `pre`, `code`, `kbd`, `script`, `style` and `svg` is
never a message, and neither is an element with `translate="no"`. So
commands, file names, YAML keys and the diagrams stay as they are. The
translators keep product and package names and decision note numbers.

### Right to left, and fonts

The Arabic pages have `dir="rtl"`. The stylesheet uses logical properties
(`padding-inline-start`, `border-inline-start`, `inset-inline-start`), so
one stylesheet serves both directions. Code, commands, the terminal and the
diagrams stay left to right. The site uses system font stacks only, with
Chinese and Arabic system fonts in the stack of those languages; it
downloads no font.

### The notice, and a review

Each translated page shows a notice in its language: the translation is not
yet reviewed by a native speaker, and the English page is the reference. The
notice goes away for a language when a native speaker signs it off: add a
line to `po/REVIEWED` with the PO name of the language and the pull request
of the review, then run `build`. The check requires the notice on every page
of a language that is not reviewed, or whose PO file has an untranslated or
fuzzy message.

### What the check adds for the languages

`tools/sitecheck.py` also checks that every language has every English page
and no other page; that each page has a hreflang link for every language and
`x-default`, and that each link names the same page in that language, which
links back; that each page has the right `lang`, and each Arabic page
`dir="rtl"`; the notice rule above; and, through `tools/i18n.py check`, that
the template, the PO files and the pages are up to date and that no
translation changes its markup. The usual link check covers the pages of
every language.

### The application pages

The pages at `/apps/NAME/` come from the page tool of the `.github`
repository and are not in this tree. A translated page links to them as
they are, in English.
