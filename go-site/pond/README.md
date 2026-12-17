# Veranda BY · Cyber Pond

Go continues to serve the public storefront. The public route handlers use the existing PostgreSQL pool, price policy, product IDs, cart key and order endpoint. No database migration or production configuration change is required by this branch. The WordPress paths still provide brand and product images.

## Local review

From `go-site/pond` on macOS with Chrome, Go, Node 24 and PostgreSQL 16 available, run

```sh
npm ci --ignore-scripts
npm run build
node sample.mjs
bash preview.sh
```

Open http://127.0.0.1:8150/ on this computer. Stop the review server with Ctrl+C in the terminal running preview.sh. The Go test runner may print an interrupt message when stopped. The local cluster uses a private Unix socket under a temporary directory, with no production DSN, admin routes or notification worker. Use test contact details only. Local preview redirects image requests to the shop’s public media URLs. It shares the cart key with any other project served from the same origin. A fresh browser profile isolates the cart.

The ignored .sample.json file is a snapshot of public catalog pages. It includes the listed configurations and prices at capture time. Model previews and a limited set of product descriptions and photos are available. The capture does not fetch every SKU gallery. Refresh with node sample.mjs and restart if the sample is stale. The original Moscow pricing window and freshness checks still apply. The snapshot is for QA only. Do not import it into a live database.

## Implementation

- The approved side elevation is the source for iris.webp. rig.mjs lofts the animal from closed contours, skins the torso and articulated limbs to 20 bones, and exports seven clips to the Meshopt-compressed iris-profile.glb. Its enamel uses UVs from this profile plus lighting from the environment. The camera stays close to the side elevation. The rig is not a full turntable asset. The prior study remains separate.
- studio.mjs generates an RGBE lighting environment, creates an etched KTX2 roughness map and copies the Basis decoder from Three.js. The compiled resources live in ../static/pond. The serving binary needs no npm runtime.
- scene.js binds one camera and AnimationMixer to the measured chapter positions through GSAP ScrollTrigger. water.js projects the original environment, fills regions behind the frog in the shader, and adds a live reflection and ripples. pavilion.js builds the orbit and luminous display. Four additional photographic environments are backgrounds in worlds.webp, generated together with the built-in ImageGen using worlds-prompt.txt. Their shelf positions drive the contact points. They do not have geometry behind the illustrated surfaces.
- journey.js controls the two product carousels, lighting, touch and keyboard input independently from the WebGL bundle. Both carousels remain available with reduced motion or WebGL disabled. The original hero illustration is the initial poster and fallback. The spotlight links to an active silver iPhone 18 Pro only when present.
- For a local-only snapshot served by an existing review server, run `POND_SNAPSHOT=1 go test -run TestJourneySnapshot` from go-site and visit /static/pond/review.html. This uses the ignored sample data and bypasses PostgreSQL for the homepage only. Exclude review.html and the local compatibility entry start.js from distribution.
- The catalog keeps the 24-model pagination. Within each section on a page, models with photos come first. The model link prefers an exact configuration at its displayed starting price. The variant list remains exhaustive. Attribute links only appear for matching variants in the same model. Each link loads its own server-rendered page. Availability follows the pre-existing displayed-price predicate, with final confirmation by a manager.
- New arrivals use the highest active product IDs with photos in selected categories. This identifies additions to the shop, not manufacturer launch dates.

## Checks

From go-site run `go test ./...` and `go vet ./...`. From pond, with the isolated review server running, run

```sh
export PLAYWRIGHT_BROWSERS_PATH="$PWD/node_modules/.browsers"
./node_modules/.bin/playwright install firefox webkit
node qa.mjs chromium firefox webkit
```

The test uses fresh browser contexts and submits only to the loopback preview. It checks scroll direction, canvas persistence, reduced motion on reload, WebGL fallback, filtering, variant links, image zoom, cart quantities, delivery controls, saved order ID and idempotent retry. The tests use the iPhone 17 entries in the December 2026 catalog sample. A change to that assortment may require updating the test selection.

Before release, compare with the current server version and test on physical iOS and Android devices, with production-equivalent staging media, live offer synchronization and a separate notification destination. No production deployment is part of the preview.
