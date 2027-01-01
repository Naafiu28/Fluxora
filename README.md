<p align="center">
  <a href="https://naafiu28.github.io/Fluxora/"><img src="assets/images/day.webp" alt="Fluxora showing an apartment building on the left, with bills, repairs and visitors for the day on the right" width="100%"></a>
</p>

<h1 align="center">Fluxora</h1>

<p align="center">
  Bills, repairs, visitors and shared rooms for one apartment building, on one screen.<br>
  <b><a href="https://naafiu28.github.io/Fluxora/">Open the live demo</a></b>
</p>

<p align="center">
  <a href="https://github.com/Naafiu28/Fluxora/actions/workflows/ci.yml"><img src="https://github.com/Naafiu28/Fluxora/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/Naafiu28/Fluxora/actions/workflows/pages.yml"><img src="https://github.com/Naafiu28/Fluxora/actions/workflows/pages.yml/badge.svg" alt="Live demo"></a>
</p>

The building is the menu. Lit windows are lived in, dark ones are to let, and taped ones are under repair. Tap a flat to see only that flat, the gate for visitors, or the roof to book the hall.

It runs on the Python standard library and SQLite. There is nothing to install.

## Run it

```bash
git clone https://github.com/Naafiu28/Fluxora.git
cd Fluxora
python app.py
```

Open http://127.0.0.1:8080. The first start creates a demo building, with dates set around today.

| Sign in as | Username | Password | Can do |
| :-- | :-- | :-- | :-- |
| Building admin | `admin` | `admin123` | Everything |
| Committee | `committee` | `comm123` | Everything |
| Resident of A-101 | `resident` | `res1234` | Own bills, repairs, visitors and bookings |
| Gate | `guard` | `guard123` | Let visitors in and out |
| Maintenance | `staff` | `staff123` | Work through repairs |

### With Docker

```bash
docker build -t fluxora .
docker run -p 8080:8080 -v fluxora:/data -e FLUXORA_SECRET_KEY=$(openssl rand -hex 32) fluxora
```

### For a real building

Copy `.env.example` to `.env`, set `FLUXORA_SECRET_KEY`, and set `FLUXORA_DEMO=0`. The app then starts empty and creates one `admin` account. Put it behind a web server that handles HTTPS.

## Who can see what

The server decides, not the page. Every request needs a signed token, and the role is read from the database each time.

- Residents get their own flat only. Another flat's bill answers "not found", the same as one that does not exist.
- The gate sees names and today's passes, and no money.
- In the room calendar, residents see that a slot is taken but not by whom.
- After eight wrong passwords in five minutes, that name has to wait.

<p align="center"><img src="assets/images/night.webp" alt="Night theme with the shared room calendar open" width="100%"></p>

## How it is put together

```mermaid
flowchart LR
  subgraph Browser
    UI[web/app.js]
  end
  UI -->|JSON over HTTP| API[app.py]
  API --> S[fluxora/service.py<br>rules and roles]
  S --> D[(SQLite)]
  UI -.->|live demo only| M[web/demo.js<br>same rules, in the browser]
  C[tests/contract.json] --- API
  C --- M
```

The public demo has no server, so `web/demo.js` repeats the rules in JavaScript. To keep the two honest, `tests/contract.json` lists 48 requests with the answers they must get, and CI runs the list against both.

`sql/schema_mysql.sql` is the same schema for MySQL 8. CI loads it into a real MySQL server and checks that a double booking is refused.

<details>
<summary><b>API</b></summary>

| Method | Address | |
| :-- | :-- | :-- |
| POST | `/api/auth/login` | Returns a token that lasts a day |
| GET | `/api/me`, `/api/summary` | |
| GET | `/api/units`, `/api/invoices`, `/api/tickets`, `/api/visitors`, `/api/bookings`, `/api/notices` | Filtered by role |
| POST | `/api/invoices/{id}/pay` | |
| POST | `/api/tickets`, `/api/tickets/{id}/status` | |
| POST | `/api/visitors`, `/api/visitors/{id}/checkin`, `checkout`, `cancel` | |
| POST | `/api/bookings`, `/api/bookings/{id}/cancel` | |
| POST | `/api/notices` | |

Send `Authorization: Bearer <token>`. Errors look like `{"error": "That room is already booked for this time."}`.
</details>

## Test it

```bash
pip install pytest
python -m pytest
node --test tests/*.test.mjs
```

## Credits

The idea of a building management app comes from [MdAhbab/Fluxora](https://github.com/MdAhbab/Fluxora), which uses Django and React. This one is a separate, smaller build. Typeface: [Instrument Sans](https://github.com/Instrument/instrument-sans) (SIL OFL).

MIT licence, see [LICENSE](LICENSE).
