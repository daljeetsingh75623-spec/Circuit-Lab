# Circuit Lab frontend

Extract the ZIP before starting. This is the editable HTML, CSS and JavaScript source of the Circuit Lab workspace. Use the sun or moon button to switch themes. Your browser saves the selection. The animated chip illustrates current flow and has a pause button. No build, npm install, API key or sign-in is required.

## Run on Windows

With Node.js 18 or newer installed, double-click Start-Circuit-Lab.cmd. Keep the console open. Alternatively, open Command Prompt in the folder containing package.json and run `npm run dev`. Open http://127.0.0.1:5176/ and press Ctrl+C in the console to stop.

If port 5176 is busy, run `set PORT=5177` in CMD before `npm run dev` and use the URL printed in the console.

## Python alternative

From this folder, run `py -m http.server 5176 --bind 127.0.0.1 --directory public` on Windows or substitute `python3` for `py` on macOS or Linux. Use the same local URL. Serve the pages over HTTP so that storage and relative navigation work across pages.

## Try the CTLE workflow

1. Open Start chat and select Try a CTLE example, or visit http://127.0.0.1:5176/chat.html?example=ctle directly.
2. Press Enter to submit. Shift+Enter inserts a line break.
3. Check that the I/O rating is 2 V, supply is 1.1 V, vCM is 0.55 V and GBWP is 100 kHz. Confirm which circuit block the bandwidth applies to in the brief.
4. Select Review design prompt, then Continue to Design Studio. Inspect the functional diagram and open the AC and transient test plan. Export the design brief as JSON.
5. Use the Circuit Lab logo to return home. The op-amp example demonstrates transistor edits, illustrative simulation, optimisation and revisions.

## Source guide
 
- public/flow.js draws the animated chip using inline SVG. It respects reduced-motion settings.
- public/theme.js manages light and dark mode across pages.

- public/index.html and public/home.js implement the landing page and app entry.
- public/chat.html and public/chat.js implement the conversation.
- public/requirements.html and public/home.js implement prompt review.
- public/studio.js implements projects, the op-amp schematic, netlist and reports.
- public/ctle.js contains CTLE parsing, architecture and the verification plan.
- public/base.css and public/home.css define layout, themes and responsive styles.
- server.cjs serves the static files locally using built-in Node modules.

## Scope

Chat uses local pattern matching. Review the parsed values carefully. The CTLE architecture is a fixed concept diagram. Op-amp simulation values are examples. There is no live AI, circuit synthesis, PDK, Cadence, Maestro or SPICE connection. The CTLE export is a brief and test plan only. Projects use browser local storage and chat drafts use session storage. Use the same browser, host and port to reopen local projects. The hosted prototype has separate storage.
