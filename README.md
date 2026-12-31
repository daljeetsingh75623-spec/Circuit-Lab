# Circuit Lab

Circuit Lab combines a Vite and React frontend with a FastAPI engineering backend. See [Workflow setup, verification and limitations](WORKFLOW.md) for installation, database migrations, SKY130A, ngspice and shared deployment. Start the API before using connected chat. The Windows launcher starts the frontend only.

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

## Try connected chat

Open [Chat](http://127.0.0.1:5176/chat.html) and enter “Design a five-stage CMOS ring oscillator using IC04.” Send “Use SKY130A.” Review the saved checks and architecture before approving. For an ideal network, try “RC low-pass filter with 1 kΩ and 100 nF.” Choose Start Local Demo explicitly for a browser-only draft. The original demo workspaces and standalone requirements editor remain separate from approved workflow revisions.

See the [electrical simulation guide](NGSPICE.md) for Ngspice setup, the revision API, measured acceptance results and execution logs.
