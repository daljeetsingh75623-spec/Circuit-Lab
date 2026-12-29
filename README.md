# Circuit Lab

- frontend/ contains the React app, Vite configuration and browser tests.
- backend/ is reserved for API and engineering services.

## Run the frontend

Circuit Lab uses React, JavaScript and Vite. Install Node.js 22.12 or newer with npm. In the project folder, run

```sh
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5176/ and press Ctrl+C to stop. On Windows, you can also double-click Start-Circuit-Lab.cmd to install dependencies on first launch and open the app. Use the theme button to switch modes and the pause button to stop the chip animation.

Run `npm run build` to generate the three pages in `dist/`, then `npm run preview` to serve the build locally. Stop the dev server first because both use port 5176. To change ports in Windows CMD, run `set PORT=5177` before starting the server.

## Browser tests

Run `npx playwright install chromium` once and then `npm test`. To use an installed Microsoft Edge instead, set `$env:BROWSER_CHANNEL="msedge"` in PowerShell. Set `$env:TEST_BUILD="1"` to test a previously built production bundle.

## Try the CTLE workflow

1. Open Start chat and select Try a CTLE example, or visit http://127.0.0.1:5176/chat.html?example=ctle directly.
2. Press Enter to submit. Shift+Enter inserts a line break.
3. Check that the I/O rating is 2 V, supply is 1.1 V, vCM is 0.55 V and GBWP is 100 kHz. Confirm which circuit block the bandwidth applies to in the brief.
4. Select Review design prompt, then Continue to Design Studio. Inspect the functional diagram and open the AC and transient test plan. Export the design brief as JSON.
5. Use the Circuit Lab logo to return home. The op-amp example demonstrates transistor edits, illustrative simulation, optimisation and revisions.

## Source guide

All paths below are relative to frontend/.

- The three HTML entries share `src/main.jsx` for navigation and project state.
- `src/ui.jsx` contains shared controls and theme handling. `src/Chip.jsx` draws the animated chip.
- `src/Conversation.jsx` handles chat and prompt review. `src/design.js` contains parsing, project defaults and export helpers.
- `src/Studio.jsx`, `src/Board.jsx` and `src/Copilot.jsx` implement the op-amp workspace.
- `src/Equalizer.jsx` shows the CTLE architecture and test plan.
- `src/base.css` and `src/home.css` define layout, themes and responsive styles.

## Scope

Chat uses local pattern matching. Review the parsed values carefully. The CTLE architecture is a fixed concept diagram. Op-amp simulation values are examples. There is no live AI, circuit synthesis, PDK, Cadence, Maestro or SPICE connection. The CTLE export is a brief and test plan only. Projects use browser local storage and chat drafts use session storage. Use the same browser, host and port to reopen local projects. The hosted prototype has separate storage.
