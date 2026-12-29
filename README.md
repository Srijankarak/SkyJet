# SkyJet

Search flights across India, choose a seat and manage a round trip from one browser session. SkyJet covers 86 domestic airports, displays fares in INR and shows local times in IST.

**Portfolio demo** | [Mobile view](frontend/previews/390.png) | [Flight results](frontend/previews/search.png) | [Seat selection](frontend/previews/seats.png) | [Run locally](#run-locally) | [Tests](#verify-the-project)

![SkyJet flight search on desktop](frontend/previews/1280.png)

**What is real?** Accounts, saved bookings and cancellations persist in PostgreSQL. Optional SerpApi searches return Google Flights listings. Without credentials or when a live lookup fails, the UI labels the sample itineraries. Seat assignments and reservation references are simulated. Checkout supports an offline demo and [Razorpay Test Mode](backend/README.md#razorpay-test-mode) in INR. Paid demo bookings have a downloadable [PDF itinerary](backend/README.md#demo-ticket-pdfs) in **My trips**. No money changes hands or airline tickets are issued.

## Try a round trip

1. Register with sample details and search **New Delhi (DEL) to Bengaluru (BLR)** for two future dates.
2. Compare prices, duration and departure times. A live round trip requests return options after you select the outbound flight.
3. Select a flight and use fictional passenger details. Choose seats separately under **Outbound** and **Return**. SkyJet assigns seats automatically on skipped legs. The remaining counts reflect the local demo cabin, including active holds.
4. Simulate payment, open **My trips**, cancel the booking and refresh to check its status.

For a [checkout recovery demo](backend/README.md#checkout-saga), use a new booking and choose **Ticket fails after payment** under **Demo scenario**. Watch the refund and seat release in **Checkout activity**.

| Compare itineraries | Choose a seat |
| --- | --- |
| ![Domestic round trip and sorting controls](frontend/previews/search.png) | ![Seat map in the demo booking flow](frontend/previews/seats.png) |

## Engineering highlights

| Failure scenario | Implementation | How to verify |
| --- | --- | --- |
| The browser retries a booking after a lost response | A transaction lock serializes the same user's retries. A unique constraint protects the saved attempt. Reusing the key with a different payload returns HTTP 409. | [Four concurrent submissions](backend/tests/test_booking_reliability.py) |
| A test payment arrives twice or after cancellation | The API verifies the amount and signature, records webhook IDs and serializes changes per booking. A late capture schedules a test refund. | [Razorpay tests](backend/tests/test_razorpay.py) |
| Two people select the same seat | A [10-minute hold](backend/README.md#temporary-seat-holds-and-live-updates) protects all legs in one transaction. Server-Sent Events update the other seat map. | [Concurrency and expiry tests](backend/tests/test_seat_holds.py) |
| A fare changes in the browser | The API checks the submitted itinerary and price against the cached quote. PostgreSQL stores the fare with two decimal places. | [Quote validation](backend/external_services/domestic_demo.py) |
| Several users search while provider quota is low | Redis shares cached results for an hour. An atomic reservation caps new requests per IST day. Refreshes only check the cache. | [Search and quota tests](backend/tests/test_serp_fares.py) |
| Demo ticket issuance fails after payment | A [checkout Saga](backend/application/bookings/checkout_saga.py) refunds the simulated capture, releases seats and cancels the booking. Interrupted steps resume from PostgreSQL. | [Compensation and recovery tests](backend/tests/test_checkout_saga.py) |
| Kafka is unavailable after checkout | Creation and cancellation write an event in the same transaction as the booking change. The worker retries until Kafka acknowledges it, keeping events ordered per booking. | [Outbox delivery](backend/infrastructure/bookings/outbox.py) |
| A test accidentally targets application data | Pytest requires a separate database named `skyjet_test` and creates a unique schema for each run. | [Database guard](backend/tests/test_isolation.py) |

## Architecture

```mermaid
flowchart LR
  Browser[Next.js + TypeScript] --> API[FastAPI]
  API --> DB[(PostgreSQL)]
  API --> Cache[(Redis)]
  API -->|Optional search| Flights[SerpApi]
  DB -->|Pending booking events| Relay[Outbox worker]
  Relay --> Kafka
  Kafka --> Notifications[Notification consumer]
  Notifications -->|Email jobs and in-app alerts| DB
  DB -->|Due jobs| Worker[Delivery worker]
  Worker --> Mailpit[Local inbox]
  Worker -->|Live alerts| Cache
```

The backend is a modular monolith. [Routes](backend/routers/flights.py) handle HTTP, [use cases](backend/application/bookings) coordinate booking operations and [adapters](backend/infrastructure/bookings) connect them to storage and messaging.

## Repository layout

The SkyJet folder is the repository root. Open this folder in your editor and run the local setup commands from here.

| Directory | Responsibility |
| --- | --- |
| [frontend](frontend) | Next.js application and browser smoke test |
| [backend](backend) | FastAPI API, notification worker, migrations, Docker Compose and tests |
| [.github](.github) | GitHub Actions workflows and scripts used by CI and deployment |
| [infra/terraform](infra/terraform) | AWS infrastructure definitions for EC2 and EKS staging |
| [infra/helm](infra/helm) | Kubernetes charts for the backend, secrets and monitoring |
| [infra/gitops](infra/gitops) | Argo CD applications and environment values |
| [scripts](scripts) | Developer tools for local Kubernetes |
| mobile and shared | Reserved directories with no executable code |

The [infrastructure guide](infra/README.md) lists deployment prerequisites. Local development uses Docker Compose.

## Run locally

Use Docker Desktop with a recent Compose v2 release and Node.js 22. The commands below run in PowerShell from the repository root. On a fresh checkout, create a private local configuration with a random signing key.

```powershell
Set-Location backend
if (-not (Test-Path .env)) {
  node -e "const fs=require('node:fs'); const key=require('node:crypto').randomBytes(32).toString('hex'); fs.writeFileSync('.env',fs.readFileSync('.env.example','utf8').replace(/^SECRET_KEY=.*/m,'SECRET_KEY='+key),{flag:'wx'})"
}
docker compose -f compose.yaml -f compose.local.yaml --profile local up -d --wait db redis kafka
docker compose -f compose.yaml -f compose.local.yaml build fastapi-app
docker compose -f compose.yaml -f compose.local.yaml --profile local run --rm migrate upgrade head
docker compose -f compose.yaml -f compose.local.yaml --profile local up -d fastapi-app notification-worker mailpit
Set-Location ../frontend
npm ci
npm run dev -- --hostname 127.0.0.1 --port 3228
```

Open [SkyJet](http://localhost:3228), [local email inbox](http://localhost:8025), [API docs](http://localhost:8000/docs) or [readiness](http://localhost:8000/ready). Use localhost consistently for sign-in cookies. No flight API key is required to try the demo. See [backend configuration](backend/README.md) for optional search and notification settings.

### Public contact details

Set `NEXT_PUBLIC_SUPPORT_EMAIL` in `frontend/.env.local` and `SUPPORT_EMAIL` in `backend/.env` to the same public support address. The website and email templates default to `support@skyjet.example` for demos. The browser exposes any `NEXT_PUBLIC_` value. Keep passwords, API keys and signing secrets on the server.

## Verify the project

The [CI workflow](.github/workflows/skyjet-ci.yml) checks database migrations, backend tests, frontend lint and a production build with type checking. The test stack uses temporary PostgreSQL storage and has no outbound network access at runtime.

```powershell
# From the repository root
Set-Location backend
docker compose -f compose.test.yaml up --build --exit-code-from tests
docker compose -f compose.test.yaml down
Set-Location ../frontend
npm ci
npm run lint
npm run build
```

Run `npm run test:demo` from `frontend` with both local servers running and Microsoft Edge installed. The [browser test](frontend/check-booking.cjs) checks mobile widths and completes a demo booking without spending flight API quota.

The [API smoke test](backend/tests/local_smoke.py) covers sign-up, search, seat selection, booking retries, simulated payment and cancellation. Run it against a local demo only.

## Scope and limitations

- The notification worker captures email locally in Mailpit. Use fictional accounts. Anyone on this computer with access to the inbox can see all local mail, including password resets. The bell shows personal alerts and email activity. See the [delivery and retry policy](backend/README.md#notification-delivery).
- Search quotes expire. A round trip can consume two provider requests. The default daily budget is five attempts across the application.
- The Terraform, Helm and GitOps directories contain infrastructure configurations. They are separate from this local demo and do not establish that a public AWS environment is running.

