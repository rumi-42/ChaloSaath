# ChaloSaath

**Different preferences. One shared journey.**  
Build for Bharat · Everyday access for all · Extension of the Round 1 idea

Group trips get stuck when dates, spending limits, travel cities and access needs end up scattered across messages. ChaloSaath lets college friends, working professionals, families and retired reunion groups say what they need, review what was heard and approve a feasible plan together.

## Start the prototype

From the repository root, run:

```sh
docker compose up --build
```

Compose builds React and FastAPI, starts the proxy after the API is healthy, initializes SQLite, seeds 12 destinations and attaches a persistent named volume. Initial image and package downloads need internet. No API key or .env file is required.

Open [ChaloSaath at localhost:3000](http://localhost:3000). Open the same address in a second browser profile or private window for an independent participant. From other devices, publish behind HTTPS and share that hostname. A localhost invitation is specific to the device that opens it.

```sh
docker compose ps
docker compose restart
docker compose down
```

The first command shows service health. Restart preserves the named volume. Down stops and removes containers while preserving the stored trips.

**Clean-start verification deletes the project's Docker volume and every locally stored trip. Use a disposable project or back up the volume first.**

```sh
docker compose down -v
docker compose up --build
```

The first command removes the project's containers and volume. The second builds and initializes a fresh instance. To verify persistence separately, create a room, keep the browser tab open, restart the services and reload that room.

## Voice compatibility and privacy

Use a desktop browser which exposes Web Speech recognition, such as a compatible Chrome configuration. Allow microphone access and test one utterance before recording. The recognizer uses Indian English or Hindi as selected. Hinglish uses the Hindi recognition locale and the same mixed-language parser. Browser support, accent recognition, code switching and installed Hindi synthesis voices vary. A browser vendor may require a network connection and process microphone audio remotely. ChaloSaath receives text and stores structured preferences. It stores no voice recordings.

Recognition may send a final utterance automatically. Low confidence pauses submission so the user can repeat or edit. The visible editable transcript supports keyboards, unsupported browsers and microphone errors. Use short date ranges and explicit maximum prices. The backend asks for missing origin, dates or spending limit one at a time. Say “confirm” or “सही है” only after reviewing the values. Large text, high contrast, slower speech and repeat playback are available. Reunion mode schedules a gentler fallback without assigning a mobility restriction to everyone.

Room codes are invitations. Each participant receives a separate random bearer credential and can change only their own preferences and approval. SQLite stores hashed tokens. Individual spending caps, draft preferences and personal cost breakdowns stay out of shared responses. Group totals and satisfaction indicators are shared and can reveal approximate information in small rooms. Demo identities are intentionally switchable from the browser that creates the fixture. Bookmarking a room code does not recover a lost member session. Use synthetic data on public instances until stronger identity, expiry, deletion and abuse controls are in place.

## Demo walkthrough

1. Use the microphone on the home screen and say “Create a reunion trip for my college friends in December.” Copy the invitation. Join from a second independent profile. The original room should show the new traveller.
2. In the live room, choose an upcoming date range shared by both members. Example inputs for December 2026:
   - English: “I am from Delhi, 5 December 2026 to 7 December 2026. My maximum budget is 8000 rupees. I prefer mountains.”
   - Hindi: “मैं पटना से हूँ। 5 दिसंबर 2026 से 7 दिसंबर 2026 तक उपलब्ध हूँ। बजट दस हजार रुपये है। ज़्यादा पैदल नहीं चल सकता। आरामदायक होटल चाहिए।”
   - Hinglish correction: “Nahi, budget 10 hazaar hai. Shaant jagah aur cafés chahiye.”
3. Read each origin, exact date range and cap back, then say “confirm” or “सही है”. Test a conflicting window by submitting a range that does not overlap and confirming it. Restore the shared range to continue.
4. Return to the home screen and select **Try six-member demo** to see a larger reunion. Asha wants mountains within ₹8,000. Kabir wants rafting. Meera prefers cafés and sightseeing. Raj wants short walks and comfortable travel. Tara joins late from Patna. Dev has a lower cap and returns early. The fixture fills preferences only. The engine computes all options.
5. Review conflicts and at least three proposals when feasible. Select the leading option, compare average and lowest fit, then open **Group plan** and **My plan**. Use the demo traveller selector to inspect all six profiles. A real room uses separate browser sessions.
6. With the leading itinerary, switch to Tara. Say “I can arrive one day earlier” and confirm. Watch the same destination and existing dates update if still feasible. If the change would break shared availability, the app clears the invalid plan and surfaces alternatives.
7. Select **Approve or request changes** and speak “I approve” for each member. To show negotiation, ask “Hotel change kar do”, then switch to **Update preferences** or select another proposal before reapproving. The finalized label requires every member to approve.

## Architecture

```mermaid
flowchart LR
    M[Microphone and browser speech service] --> F[React voice interface]
    F <-->|REST and WebSocket| N[Nginx same-origin proxy]
    N <--> A[FastAPI]
    A --> P[Multilingual parser and constraint planner]
    A <--> S[(SQLite rooms, memberships, catalogue and revisions)]
    P --> I[Group and individual itineraries]
```

- **Frontend** uses React, TypeScript, Vite and Tailwind CSS. Nginx serves the compiled client and proxies API and WebSocket traffic.
- **Backend** uses Python and FastAPI. SQLite transactions serialize room mutations. Revision events notify clients to fetch a fresh, authorized view.
- **Consensus** enumerates destination and date windows, intersects actual attendance spans, and rejects options violating a cap, blocked date, required access level or scope. It calculates per-person fit from destination type (25%), activities (25%), travel (20%), budget (20%) and stay (10%). A duration mismatch applies a small penalty. Ranking uses 0.65 × average plus 0.35 × minimum. The constants are in planner.py.
- **Replanning** first reevaluates the selected destination and dates. Affected members review revised logistics. A previously approved plan that becomes infeasible returns to proposal selection. The revision history remains in SQLite.
- **Booking** uses a local catalogue, simulated availability, estimated return transport, accommodation, meals and activity costs. No reservation or payment is initiated. The itinerary contains a provider checklist and a link to IRCTC.

## Developer checks

In the backend directory:

```sh
python -m venv .venv
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m uvicorn app.main:app --port 8000
```

The first command creates an isolated environment. Activate it before the other commands, or use its Python executable. The next command installs FastAPI and test dependencies. Pytest runs parser, optimizer and API workflows. Uvicorn starts the local API.

In the frontend directory, with Node 22 or newer:

```sh
npm ci
npm test
npm run build
npm run dev
```

The first command installs the locked dependencies. Vitest covers speech helpers and preference summaries. The build type-checks and bundles the client. The dev server serves it at port 3000 and proxies to Uvicorn.

## Known limits and launch

The parser recognizes a bounded set of cities, date patterns, Indian number expressions and preferences. Regional languages, free-form itinerary editing, live fare lookup, room recovery, user accounts and local Whisper or LLM integration are deferred. Accessibility and meal options are catalogue estimates that require provider confirmation. The prototype does not verify medical facilities.

Start with campus travel and friend groups, then test reunion planning with alumni associations, retired employee groups and senior communities. Expand through families, residential communities and WhatsApp referrals. Add verified travel-provider integrations only after validating the planning workflow.

Proposed pilot targets are 100 groups and 500–800 participants, 70% lower active planning time compared with their usual process, 80% of groups reaching unanimous approval and 80% of older participants completing the workflow independently. None are measured results.

For optional hosting, run Compose on a Linux host with a persistent disk, bind the frontend behind an HTTPS reverse proxy and forward WebSocket upgrades. Retain SQLite backups and use the public HTTPS origin for invitations. Review the limitations above before accepting real user data.

See [the demo script](DEMO_SCRIPT.md) and [the verification report](VERIFICATION.md).
